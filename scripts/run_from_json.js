import http from 'k6/http';
import { check } from 'k6';
import { Trend, Counter } from 'k6/metrics';
import { htmlReport } from "https://raw.githubusercontent.com/benc-uk/k6-reporter/main/dist/bundle.js";


/* =========================================================
   CARGA DE CONFIGURACIÓN
========================================================= */

const jsonFile = __ENV.K6_JSON;

if (!jsonFile) {
    throw new Error('No se recibió la variable K6_JSON');
}

const cfg = JSON.parse(open(jsonFile));

function normalizeThresholds(thresholds) {
    if (!thresholds) {
        return {};
    }

    const normalized = {};

    for (const metric in thresholds) {
        normalized[metric] = thresholds[metric].map(rule => {
            let r = rule
                .replace(/&lt;/g, '<')
                .replace(/&gt;/g, '>')
                .replace(/&amp;/g, '&');

            r = r.replace(/^p90</, 'p(90)<');
            r = r.replace(/^p95</, 'p(95)<');
            r = r.replace(/^p99</, 'p(99)<');

            return r;
        });
    }

    return normalized;
}
console.log(
  JSON.stringify(
      cfg.Performance.thresholds,
      null,
      2
  )
);

if (cfg.Performance?.thresholds) {
    cfg.Performance.thresholds = normalizeThresholds(
        cfg.Performance.thresholds
    );
}

const proto = cfg.Proto || 'https';

let host = cfg.Host || '';

host = host
    .replace(/^http:\/\//i, '')
    .replace(/^https:\/\//i, '');

const uri = cfg.URI || '/';

const method = (cfg.Metodo || 'GET').toUpperCase();

const url = `${proto}://${host}${uri}`;

/* =========================================================
   MÉTRICAS PERSONALIZADAS
========================================================= */

const responseTime = new Trend('response_time');
const successRequests = new Counter('success_requests');
const failedRequests = new Counter('failed_requests');

/* =========================================================
   OPTIONS DINÁMICAS
========================================================= */

export const options = cfg.Performance
    ? {
          scenarios: {
              main: cfg.Performance.scenario,
          },
          thresholds: cfg.Performance.thresholds || {},
      }
    : {
          vus: 1,
          duration: '30s',
      };

/* =========================================================
   EJECUCIÓN
========================================================= */

export default function () {
    const params = {
        headers: cfg.Header || {},
        tags: {
            endpoint: uri,
            method: method,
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

    responseTime.add(
        res.timings.duration
    );

    const expectedStatus =
        cfg.Checks?.ExpectedStatus || 200;

    const maxResponseTime =
        cfg.Checks?.MaxResponseTime || 1000;

    const statusOk =
        res.status === expectedStatus;

    const timeOk =
        res.timings.duration <
        maxResponseTime;

    if (statusOk && timeOk) {
        successRequests.add(1);
    } else {
        failedRequests.add(1);
    }

    check(res, {
        [`status ${expectedStatus}`]: r =>
            r.status === expectedStatus,

        [`response < ${maxResponseTime} ms`]: r =>
            r.timings.duration <
            maxResponseTime,
    });
}

/* =========================================================
   HELPERS
========================================================= */

function safe(v, d = 0) {
    return v === undefined || v === null
        ? d
        : v;
}

function formatNumber(value) {
    return Number(value || 0).toLocaleString(
        'es-MX',
        {
            maximumFractionDigits: 2,
        }
    );
}

function xmlEscape(value) {
    return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&apos;');
}

/* =========================================================
   REPORTES
========================================================= */
function metricValue(metric, field) {
    if (!metric) return 0;

    if (metric.values && metric.values[field] !== undefined) {
        return metric.values[field];
    }

    if (metric[field] !== undefined) {
        return metric[field];
    }

    return 0;
}

// export function handleSummary(data) {

//     function getMetric(metric, field, def = 0) {
//         if (!metric) {
//             return def;
//         }

//         if (
//             metric.values &&
//             metric.values[field] !== undefined
//         ) {
//             return metric.values[field];
//         }

//         if (
//             metric[field] !== undefined
//         ) {
//             return metric[field];
//         }

//         return def;
//     }

//     const duration =
//         data.metrics.http_req_duration || {};

//     const checks =
//         data.metrics.checks || {};

//     const failed =
//         data.metrics.http_req_failed || {};

//     const requests =
//         data.metrics.http_reqs || {};

//     const avgDuration =
//         getMetric(duration, 'avg');

//     const minDuration =
//         getMetric(duration, 'min');

//     const maxDuration =
//         getMetric(duration, 'max');

//     const p90Duration =
//         getMetric(duration, 'p(90)');

//     const p95Duration =
//         getMetric(duration, 'p(95)');

//     const p99Duration =
//         getMetric(duration, 'p(99)');

//     const totalRequests =
//         getMetric(requests, 'count');

//     const failedRate =
//         failed.rate ??
//         failed.value ??
//         0;

//     const checksRate =
//         checks.rate ??
//         checks.value ??
//         0;

//     const passed =
//         failedRate < 0.01 &&
//         checksRate > 0.99;

//     const html = `
// <!DOCTYPE html>
// <html>
// <head>
// <meta charset="utf-8">
// <title>K6 Report</title>

// <style>

// body {
//     font-family: Arial;
//     margin: 30px;
// }

// table {
//     border-collapse: collapse;
//     width: 100%;
// }

// th,td {
//     border: 1px solid #ddd;
//     padding: 8px;
// }

// th {
//     background: #3f51b5;
//     color: white;
// }

// .ok {
//     color: green;
//     font-weight: bold;
// }

// .fail {
//     color: red;
//     font-weight: bold;
// }

// </style>

// </head>

// <body>

// <h1>K6 Performance Report</h1>

// <p>
// Resultado:
// <span class="${
//         passed
//             ? 'ok'
//             : 'fail'
//     }">
// ${passed ? 'PASS' : 'FAIL'}
// </span>
// </p>

// <h2>KPIs</h2>

// <ul>
// <li>Total Requests: ${totalRequests}</li>
// <li>Failed Rate: ${failedRate}</li>
// <li>Checks Rate: ${checksRate}</li>
// <li>Avg Response: ${avgDuration} ms</li>
// <li>P95 Response: ${p95Duration} ms</li>
// </ul>

// <h2>Response Time Summary</h2>

// <table>

// <tr>
// <th>Min</th>
// <th>Avg</th>
// <th>P90</th>
// <th>P95</th>
// <th>P99</th>
// <th>Max</th>
// </tr>

// <tr>
// <td>${minDuration}</td>
// <td>${avgDuration}</td>
// <td>${p90Duration}</td>
// <td>${p95Duration}</td>
// <td>${p99Duration}</td>
// <td>${maxDuration}</td>
// </tr>

// </table>

// <h2>Raw Summary</h2>

// <pre>
// ${JSON.stringify(data, null, 2)}
// </pre>

// </body>
// </html>
// `;

//     return {
//         "summary.json": JSON.stringify(
//             data,
//             null,
//             2
//         ),
//         "k6-report.html": html
//     };
// }

// export function handleSummary(data) {
//     return {
//         "summary.json": JSON.stringify(
//             data,
//             null,
//             2
//         )
//     };
// }


export function handleSummary(data) {

    const testcaseList = [];

    let totalTests = 0;
    let totalFailures = 0;

    const thresholds =
        data.metrics || {};

    Object.entries(thresholds).forEach(
        ([metricName, metric]) => {

            if (!metric.thresholds) {
                return;
            }

            Object.entries(metric.thresholds).forEach(
                ([thresholdName, thresholdResult]) => {

                    totalTests++;

                    if (thresholdResult.ok) {

                        testcaseList.push(`
<testcase
    classname="${metricName}"
    name="${thresholdName}">
</testcase>`);

                    } else {

                        totalFailures++;

                        testcaseList.push(`
<testcase
    classname="${metricName}"
    name="${thresholdName}">
    <failure message="Threshold failed">
Metric: ${metricName}
Threshold: ${thresholdName}
Result: FAILED
    </failure>
</testcase>`);

                    }
                }
            );
        }
    );

    const junit = `<?xml version="1.0" encoding="UTF-8"?>
<testsuite
    name="k6-performance"
    tests="${totalTests}"
    failures="${totalFailures}">

    ${testcaseList.join("")}

</testsuite>`;

    return {
        "summary.json": JSON.stringify(
            data,
            null,
            2
        ),
        "k6-report.xml": junit
    };
}