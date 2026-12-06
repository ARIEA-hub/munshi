# Evaluation on data/test-hard

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1485 | 1485 |
| Booked with no person | 73.5% | 89.8% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 82.3% | 82.3% |
| Alarms that were real (precision) | 97.0% | 97.0% |
| Bill fields read correctly | 99.5% | 99.5% |
| Input-credit status correct | 77.0% | 77.0% |
| GST payable exact to the rupee, before any person | 55.0% | 55.0% |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 98.9% | 98.9% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 4.75 | 0.50 |
| Category questions, month 3 | 4.30 | 0.25 |
| Questions for people per client-month | 8.4 | 4.4 |
| ...for the firm reviewer | 5.7 | 1.6 |
| ...for the client | 2.2 | 2.2 |
| ...for the partner | 0.6 | 0.6 |
| Seconds per client-month | 0.15 | 0.05 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 21 / 33 | 21 / 33 |
| DUPLICATE_BILL | 13 / 21 | 13 / 21 |
| INVALID_GSTIN | 10 / 19 | 10 / 19 |
| MISSING_BILL | 27 / 28 | 27 / 28 |
| NOT_IN_GSTR2B | 21 / 28 | 21 / 28 |
| PERSONAL_EXPENSE | 24 / 24 | 24 / 24 |
| SHORT_PAYMENT | 39 / 41 | 39 / 41 |
| TDS_NOT_DEDUCTED | 33 / 42 | 33 / 42 |
| UNEXPLAINED_RECEIPT | 35 / 35 | 35 / 35 |
