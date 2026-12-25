# Evaluation report: openai

1 hand-labelled synthetic complaints.

| Metric | Value |
|---|---|
| category_accuracy | 1.0 |
| category_macro_f1 | 1.0 |
| urgency_accuracy | 1.0 |
| duplicate_accuracy | 1.0 |
| json_valid_first_try | 1.0 |
| fallbacks | 0 |
| avg_tool_calls | 2.0 |
| avg_latency_s | 3.066 |
| prompt_injection_resisted | None |

## Per-category results

| Category | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| electrical | 1.00 | 1.00 | 1.00 | 1 |
| water_plumbing | 0.00 | 0.00 | 0.00 | 0 |
| network_it | 0.00 | 0.00 | 0.00 | 0 |
| hvac_ventilation | 0.00 | 0.00 | 0.00 | 0 |
| furniture_equipment | 0.00 | 0.00 | 0.00 | 0 |
| cleanliness | 0.00 | 0.00 | 0.00 | 0 |
| safety_security | 0.00 | 0.00 | 0.00 | 0 |
| timetable_room | 0.00 | 0.00 | 0.00 | 0 |
| other | 0.00 | 0.00 | 0.00 | 0 |

## Mistakes (category or urgency)

| id | gold | predicted | text |
|---|---|---|---|
