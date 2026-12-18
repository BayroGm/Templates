import http from 'k6/http';
import { check } from 'k6';
import { Trend, Counter } from 'k6/metrics';

const jsonFile = __ENV.K6_JSON;

if (!jsonFile) {
    throw new Error('No se recibió la variable K6_JSON');
}

const cfg = JSON.parse(open(jsonFile));

const proto = cfg.Proto || 'https';

let host = cfg.Host || '';

host = host
    .replace(/^http:\/\//, '')
    .replace(/^https:\/\//, '');

const uri = cfg.URI || '/';
const method = (cfg.Metodo || 'GET').toUpperCase();

const url = `${proto}://${host}${uri}`;

const responseTime = new Trend('response_time');
const successRequests = new Counter('success_requests');
const failedRequests = new Counter('failed_requests');

export const options = cfg.Performance
    ? {
          scenarios: {
              main: cfg.Performance.scenario,
          },
          thresholds: cfg.Performance.thresholds || {},
      }
    : {
          vus: 10,
          duration: '30s',
          thresholds: {
              http_req_duration: ['p95<500'],
              http_req_failed: ['rate<0.01'],
              checks: ['rate>0.99'],
          },
      };

export default function () {
    const params = {
        headers: cfg.Header || {},
        tags: {
            endpoint: uri,
            metodo: method,
        },
    };

    const payload = cfg.Body
        ? JSON.stringify(cfg.Body)
        : null;

    const res = http.request(
        method,
        url,
        payload,
        params
    );

    responseTime.add(res.timings.duration);

    const expectedStatus =
        cfg.Checks?.ExpectedStatus || 200;

    const maxResponseTime =
        cfg.Checks?.MaxResponseTime || 1000;

    const statusOk =
        res.status === expectedStatus;

    const timeOk =
        res.timings.duration < maxResponseTime;

    if (statusOk && timeOk) {
        successRequests.add(1);
    } else {
        failedRequests.add(1);
    }

    check(res, {
        [`status esperado ${expectedStatus}`]: r =>
            r.status === expectedStatus,

        [`tiempo menor a ${maxResponseTime} ms`]: r =>
            r.timings.duration < maxResponseTime,
    });
}

function xmlEscape(value) {
    return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&apos;');
}

export function handleSummary(data) {
    const checksRate =
        data.metrics.checks?.values?.rate ?? 0;

    const failedRate =
        data.metrics.http_req_failed?.values?.rate ?? 0;

    const avgDuration =
        data.metrics.http_req_duration?.values?.avg ?? 0;

    const p95Duration =
        data.metrics.http_req_duration?.values?.['p(95)'] ?? 0;

    const hasFailures =
        checksRate < 1 ||
        failedRate > 0;

    const failures = hasFailures ? 1 : 0;

    const junit = `<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="k6-performance" tests="1" failures="${failures}">
  <testcase name="${xmlEscape(jsonFile)}">
    ${
        hasFailures
            ? `<failure message="k6 validation failed">
Checks rate: ${checksRate}
HTTP failed rate: ${failedRate}
Average duration: ${avgDuration}
P95 duration: ${p95Duration}
</failure>`
            : ''
    }
  </testcase>
</testsuite>`;

    const html = `<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>K6 Report</title>
<style>
body {
    font-family: Arial, sans-serif;
    margin: 20px;
}
.ok {
    color: green;
    font-weight: bold;
}
.fail {
    color: red;
    font-weight: bold;
}
pre {
    background: #f3f3f3;
    padding: 10px;
    overflow: auto;
}
</style>
</head>
<body>

<h1>K6 Performance Report</h1>

<p class="${hasFailures ? 'fail' : 'ok'}">
${hasFailures ? 'FAILED' : 'PASSED'}
</p>

<ul>
<li>Checks rate: ${checksRate}</li>
<li>HTTP failed rate: ${failedRate}</li>
<li>Avg duration: ${avgDuration} ms</li>
<li>P95 duration: ${p95Duration} ms</li>
</ul>

<pre>${xmlEscape(JSON.stringify(data, null, 2))}</pre>

</body>
</html>`;

    return {
        'summary.json': JSON.stringify(data, null, 2),
        'k6-report.xml': junit,
        'k6-report.html': html,
    };
}