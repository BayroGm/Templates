#!/bin/bash

TOKEN="5P31TgT4JMByf1zLzqhK"
API_URL="https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4/projects/1015/approval_rules"
response=$(curl --request GET --header "PRIVATE-TOKEN:$TOKEN" "$API_URL" -k)

gv_ids_array=$(echo "$response" | jq -c '.[] | select(.name == "ControlVersion") | .eligible_approvers | map(.id)')
qa_eligible_ids_array=$(echo "$response" | jq -c '.[] | select(.name == "QA") | .eligible_approvers | map(.id)')
qa_merge_ids_array=$(echo "$response" | jq -r '.[] | select(.name == "QA") | .protected_branches[].merge_access_levels[].user_id' | sort -nu)

# Elimina los corchetes iniciales y finales y los espacios
gv_ids=$(echo "$gv_ids_array" | sed 's/^\[//;s/\]$//;s/ //g')
qa_eligible_ids=$(echo "$qa_eligible_ids_array" | sed 's/^\[//;s/\]$//;s/ //g')
qa_merge_ids=$(echo "$qa_merge_ids_array" | sed 's/^\[//;s/\]$//;s/ //g')

# Crea el array combinado
combined_ids=""
if [ -n "$gv_ids" ]; then
  combined_ids="$gv_ids,"
fi
if [ -n "$qa_eligible_ids" ]; then
  combined_ids+="$qa_eligible_ids,"
fi
if [ -n "$qa_merge_ids" ]; then
  combined_ids+="$qa_merge_ids,"
fi

# Elimina la última coma si existe y añade los corchetes
if [ -n "$combined_ids" ]; then
  combined_ids="[""${combined_ids%,*}""]"
else
  combined_ids="[]"
fi

echo "IDs combinados: $combined_ids"