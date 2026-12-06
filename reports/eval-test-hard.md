# Evaluation on data/test-hard

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1501 | 1501 |
| Booked with no person | 75.6% | 90.1% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 93.6% | 93.6% |
| Alarms that were real (precision) | 99.6% | 99.6% |
| Bill fields read correctly | 99.5% | 99.5% |
| Input-credit status correct | 86.8% | 86.8% |
| GST payable exact to the rupee, before any person | 58.3% | 58.3% |
| ...months where tax came out too LOW, before any person (unsafe) | 0 | 0 |
| ...months where tax came out too high (credit held until confirmed) | 25 | 25 |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 100.0% | 100.0% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 4.15 | 0.70 |
| Category questions, month 3 | 4.00 | 0.00 |
| Questions for people per client-month | 7.4 | 3.8 |
| ...for the firm reviewer | 4.8 | 1.2 |
| ...for the client | 2.1 | 2.1 |
| ...for the partner | 0.5 | 0.5 |
| Seconds per client-month | 0.10 | 0.01 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 40 / 41 | 40 / 41 |
| DUPLICATE_BILL | 26 / 28 | 26 / 28 |
| INVALID_GSTIN | 26 / 27 | 26 / 27 |
| MISSING_BILL | 28 / 28 | 28 / 28 |
| NOT_IN_GSTR2B | 30 / 30 | 30 / 30 |
| PERSONAL_EXPENSE | 27 / 27 | 27 / 27 |
| SHORT_PAYMENT | 45 / 45 | 45 / 45 |
| TDS_NOT_DEDUCTED | 29 / 44 | 29 / 44 |
| UNEXPLAINED_RECEIPT | 28 / 28 | 28 / 28 |
