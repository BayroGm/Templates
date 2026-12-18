import sys

if len(sys.argv) < 8:
    raise SystemExit(
        "Uso: python3 rollout.py <revision> <deployment_name> <namespace> <openshift_server> <oc_deployment_type> <openshift_token> <cluster_name>"
    )

revision = sys.argv[1].strip()
deployment_name = sys.argv[2].strip()
namespace = sys.argv[3].strip()
openshift_server = sys.argv[4].strip()
oc_deployment_type = sys.argv[5].strip()
openshift_token = sys.argv[6].strip()
cluster_name = sys.argv[7].strip()

job_name = f"rollout-{cluster_name}-Rev-{revision}"
LOGIN_TEMPLATE = ".oc-login"

filename = f"pipe-rollout-{cluster_name}.yml"

job_content = f"""
{job_name}:
  stage: deploy
  extends: {LOGIN_TEMPLATE}
  when: manual
  allow_failure: true
  variables:
    OPENSHIFT_SERVER: "{openshift_server}"
    OC_DEPLOYMENT_TYPE: "{oc_deployment_type}"
    OC_NAMESPACE: "{namespace}"
    token: "{openshift_token}"
    OPENSHIFT_TOKEN: "{openshift_token}"
  image:
    name: quay.ocp.banorte.com/base/jq-git-oc:latest
  script:
    - 'echo "Ejecutando job dinámico: {job_name}"'
    - 'echo "Namespace: {namespace}"'
    - 'echo "Release/Deployment: {deployment_name}"'
    - 'echo "Target Helm revision: {revision}"'
    - 'oc project "{namespace}"'
    - 'echo "Rollback Helm del release {deployment_name} a la revision {revision}"'
    - 'helm rollback "{deployment_name}" {revision} -n "{namespace}"'
    - 'helm history "{deployment_name}" -n "{namespace}"'
"""

with open(filename, "w", encoding="utf-8") as f:
    f.write(job_content)

print(f"Job generado: {job_name} en {filename}")