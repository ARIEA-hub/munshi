# Evaluation on data/test

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1505 | 1505 |
| Booked with no person | 80.0% | 90.4% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 100.0% | 100.0% |
| Alarms that were real (precision) | 100.0% | 100.0% |
| Bill fields read correctly | 100.0% | 100.0% |
| Input-credit status correct | 100.0% | 100.0% |
| GST payable exact to the rupee, before any person | 100.0% | 100.0% |
| ...months where tax came out too LOW, before any person (unsafe) | 0 | 0 |
| ...months where tax came out too high (credit held until confirmed) | 0 | 0 |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 100.0% | 100.0% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 2.65 | 0.50 |
| Category questions, month 3 | 2.70 | 0.00 |
| Questions for people per client-month | 5.9 | 3.3 |
| ...for the firm reviewer | 2.8 | 0.2 |
| ...for the client | 2.2 | 2.2 |
| ...for the partner | 0.9 | 0.9 |
| Seconds per client-month | 0.15 | 0.01 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 34 / 34 | 34 / 34 |
| DUPLICATE_BILL | 26 / 26 | 26 / 26 |
| INVALID_GSTIN | 18 / 18 | 18 / 18 |
| MISSING_BILL | 30 / 30 | 30 / 30 |
| NOT_IN_GSTR2B | 36 / 36 | 36 / 36 |
| PERSONAL_EXPENSE | 31 / 31 | 31 / 31 |
| SHORT_PAYMENT | 43 / 43 | 43 / 43 |
| TDS_NOT_DEDUCTED | 55 / 55 | 55 / 55 |
| UNEXPLAINED_RECEIPT | 30 / 30 | 30 / 30 |
