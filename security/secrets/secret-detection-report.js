const fs = require('fs');
const jsonFile = require('./secret-scan.json');
let vulnerability = [], initialDate = new Date();
for (const file in jsonFile.results) {
    const results = jsonFile.results[file];
    results.forEach(result => {
        vulnerability.push({
            //"id": result.hashed_secret,
            "id": result.filename+result.line_number,
            "category": "secret_detection",
            "name": result.type,
            "message": result.type,
            "description": result.type,
            "cve": result.hashed_secret,
            "severity": "Critical",
            "confidence": "Unknown",
            "scanner": {
                "id": "yelpsecret",
                "name": "yelpsecret"
            },
            "location": {
                "file": result.filename,
                "commit": {
                    "sha": process.env.CI_COMMIT_SHA
                },
                "start_line": result.line_number,
                "end_line": result.line_number
            },
            "identifiers": [
                {
                    "type": "gitleaks_rule_id",
                    "name": result.type,
                    "value": result.type
                }
            ]
        })
    });
}

let gitlab = {
    'version': '15.0.4',
    'scan':
    {
        'scanner': {
            "id": "yelpsecret",
            "name": "yelpsecret",
            "url": "https://github.com/Yelp/detect-secrets",
            "vendor": {
                "name": "Microsoft"
            },
            "version": "1.5.0"
        },
        "analyzer": {
            "id": "secrets",
            "name": "secrets",
            "url": "https://github.com/Yelp/detect-secrets",
            "vendor": {
                "name": "Microsoft"
            },
            "version": "1.5.0"
        },
        'scanned_resources': '',
        "type": "secret_detection",
        'start_time': initialDate.toISOString().match(/\d{4}-\d{2}-\d{2}T\d{2}\:\d{2}\:\d{2}/)[0],
        'end_time': new Date().toISOString().match(/\d{4}-\d{2}-\d{2}T\d{2}\:\d{2}\:\d{2}/)[0],
        'status': 'success'
    }, 
    vulnerabilities: vulnerability
};
fs.writeFileSync('gl-secret-detection-report.json', JSON.stringify(gitlab));
