# Evaluation on data/test-hard

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1468 | 1468 |
| Booked with no person | 75.5% | 89.6% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 85.7% | 85.7% |
| Alarms that were real (precision) | 100.0% | 100.0% |
| Bill fields read correctly | 99.3% | 99.3% |
| Input-credit status correct | 80.5% | 80.5% |
| GST payable exact to the rupee, before any person | 53.3% | 53.3% |
| ...months where tax came out too LOW, before any person (unsafe) | 0 | 0 |
| ...months where tax came out too high (credit held until confirmed) | 28 | 28 |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 100.0% | 100.0% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 4.05 | 0.35 |
| Category questions, month 3 | 3.45 | 0.20 |
| Questions for people per client-month | 7.9 | 4.4 |
| ...for the firm reviewer | 5.0 | 1.5 |
| ...for the client | 2.2 | 2.2 |
| ...for the partner | 0.7 | 0.7 |
| Seconds per client-month | 0.13 | 0.01 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 29 / 36 | 29 / 36 |
| DUPLICATE_BILL | 18 / 26 | 18 / 26 |
| INVALID_GSTIN | 11 / 20 | 11 / 20 |
| MISSING_BILL | 25 / 25 | 25 / 25 |
| NOT_IN_GSTR2B | 31 / 40 | 31 / 40 |
| PERSONAL_EXPENSE | 22 / 22 | 22 / 22 |
| SHORT_PAYMENT | 58 / 58 | 58 / 58 |
| TDS_NOT_DEDUCTED | 40 / 51 | 40 / 51 |
| UNEXPLAINED_RECEIPT | 29 / 29 | 29 / 29 |
