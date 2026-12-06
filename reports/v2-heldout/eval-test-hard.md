# Evaluation on data/test-hard

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1522 | 1522 |
| Booked with no person | 76.3% | 90.3% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 86.5% | 86.5% |
| Alarms that were real (precision) | 99.6% | 99.6% |
| Bill fields read correctly | 99.6% | 99.6% |
| Input-credit status correct | 80.0% | 80.0% |
| GST payable exact to the rupee, before any person | 55.0% | 55.0% |
| ...months where tax came out too LOW, before any person (unsafe) | 0 | 0 |
| ...months where tax came out too high (credit held until confirmed) | 27 | 27 |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 100.0% | 100.0% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 4.25 | 0.35 |
| Category questions, month 3 | 3.90 | 0.25 |
| Questions for people per client-month | 7.7 | 4.1 |
| ...for the firm reviewer | 5.0 | 1.4 |
| ...for the client | 2.1 | 2.1 |
| ...for the partner | 0.6 | 0.6 |
| Seconds per client-month | 0.02 | 0.02 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 29 / 36 | 29 / 36 |
| DUPLICATE_BILL | 12 / 15 | 12 / 15 |
| INVALID_GSTIN | 19 / 29 | 19 / 29 |
| MISSING_BILL | 26 / 26 | 26 / 26 |
| NOT_IN_GSTR2B | 24 / 31 | 24 / 31 |
| PERSONAL_EXPENSE | 29 / 29 | 29 / 29 |
| SHORT_PAYMENT | 43 / 43 | 43 / 43 |
| TDS_NOT_DEDUCTED | 32 / 43 | 32 / 43 |
| UNEXPLAINED_RECEIPT | 30 / 30 | 30 / 30 |
