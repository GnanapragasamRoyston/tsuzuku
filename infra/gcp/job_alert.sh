#!/usr/bin/env bash
# Alerte e-mail quand un job Cloud Run (ingestion) se termine en échec (ADR 017). Idempotent.
#   PROJECT_ID=tsuzuku-prod bash infra/gcp/job_alert.sh
# Même canal e-mail que la sonde de l'API (uptime_alert.sh, à lancer avant). Le job Jikan a
# échoué chaque jour sans que personne ne soit prévenu : la sonde ne surveillait que l'API.
set -euo pipefail
: "${PROJECT_ID:?PROJECT_ID manquant}"
API="https://monitoring.googleapis.com/v3/projects/$PROJECT_ID"
token=$(gcloud auth print-access-token)
call() { curl -sS --fail-with-body -H "Authorization: Bearer $token" -H "Content-Type: application/json" "$@"; }

channel=$(call "$API/notificationChannels" | python3 -c "
import json, sys
for c in json.load(sys.stdin).get('notificationChannels', []):
    if c.get('displayName') == 'tsuzuku-email':
        print(c['name']); break")
[[ -n "$channel" ]] || { echo "Canal tsuzuku-email introuvable : lancer uptime_alert.sh d'abord" >&2; exit 1; }

exists=$(call "$API/alertPolicies" | python3 -c "
import json, sys
print(any(p.get('displayName') == 'tsuzuku-job-en-echec'
          for p in json.load(sys.stdin).get('alertPolicies', [])))")
if [[ "$exists" == "True" ]]; then echo "Règle d'alerte des jobs déjà en place."; exit 0; fi

# Une exécution terminée en échec (après la relance automatique du job) suffit à prévenir.
call -X POST "$API/alertPolicies" -d "$(python3 -c "
import json, sys
print(json.dumps({
  'displayName': 'tsuzuku-job-en-echec',
  'combiner': 'OR',
  'notificationChannels': [sys.argv[1]],
  'documentation': {'content': 'Un job d ingestion Cloud Run a échoué. Journaux : gcloud logging '
                               'read (voir docs/deploy.md, Dépannage).', 'mimeType': 'text/markdown'},
  'conditions': [{
    'displayName': 'Exécution de job en échec',
    'conditionThreshold': {
      'filter': 'metric.type=\"run.googleapis.com/job/completed_execution_count\" '
                'AND resource.type=\"cloud_run_job\" AND metric.label.result=\"failed\"',
      'comparison': 'COMPARISON_GT', 'thresholdValue': 0, 'duration': '0s',
      'trigger': {'count': 1},
      'aggregations': [{'alignmentPeriod': '300s', 'perSeriesAligner': 'ALIGN_SUM',
                        'crossSeriesReducer': 'REDUCE_SUM',
                        'groupByFields': ['resource.label.job_name']}],
    }}],
}))" "$channel")" >/dev/null
echo "Règle d'alerte des jobs créée."
