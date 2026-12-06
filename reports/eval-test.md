# Evaluation on data/test

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1490 | 1490 |
| Booked with no person | 80.6% | 91.0% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 98.9% | 98.9% |
| Alarms that were real (precision) | 100.0% | 100.0% |
| Bill fields read correctly | 100.0% | 100.0% |
| Input-credit status correct | 100.0% | 100.0% |
| GST payable exact to the rupee, before any person | 100.0% | 100.0% |
| ...months where tax came out too LOW, before any person (unsafe) | 0 | 0 |
| ...months where tax came out too high (credit held until confirmed) | 0 | 0 |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 98.9% | 98.9% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 2.40 | 0.30 |
| Category questions, month 3 | 3.00 | 0.00 |
| Questions for people per client-month | 5.5 | 2.9 |
| ...for the firm reviewer | 2.8 | 0.2 |
| ...for the client | 2.0 | 2.0 |
| ...for the partner | 0.7 | 0.7 |
| Seconds per client-month | 0.02 | 0.02 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 36 / 36 | 36 / 36 |
| DUPLICATE_BILL | 24 / 24 | 24 / 24 |
| INVALID_GSTIN | 19 / 19 | 19 / 19 |
| MISSING_BILL | 28 / 31 | 28 / 31 |
| NOT_IN_GSTR2B | 22 / 22 | 22 / 22 |
| PERSONAL_EXPENSE | 28 / 28 | 28 / 28 |
| SHORT_PAYMENT | 36 / 36 | 36 / 36 |
| TDS_NOT_DEDUCTED | 39 / 39 | 39 / 39 |
| UNEXPLAINED_RECEIPT | 29 / 29 | 29 / 29 |
