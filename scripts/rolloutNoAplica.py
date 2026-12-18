import sys

if len(sys.argv) < 8:
    raise SystemExit(
        "Uso: python3 rollout.py <revision> <deployment_name> <namespace> <openshift_server> <oc_deployment_type> <openshift_token> <cluster_name>"
    )

openshift_token = sys.argv[6].strip()
cluster_name = sys.argv[7].strip()

job_name = f"rollout-{cluster_name}"
LOGIN_TEMPLATE = ".oc-login"

filename = f"pipe-rollout-{cluster_name}.yml"

job_content = f"""
{job_name}:
  stage: deploy
  extends: {LOGIN_TEMPLATE}
  when: manual
  allow_failure: true
  variables:
  image:
    name: quay.ocp.banorte.com/base/jq-git-oc:latest
  script:
    - 'echo "No Aplica Rollout'
"""

with open(filename, "w", encoding="utf-8") as f:
    f.write(job_content)

print(f"Job generado: {job_name} en {filename}")