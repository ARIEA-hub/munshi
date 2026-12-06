# Evaluation on data/test

| Metric | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| Client-months | 60 | 60 |
| Bank lines | 1507 | 1507 |
| Booked with no person | 79.8% | 90.0% |
| ...of which correct | 100.0% | 100.0% |
| Booked wrong with no person (false-auto) | 0.0% | 0.0% |
| Planted problems found, before any person (recall) | 98.9% | 98.9% |
| Alarms that were real (precision) | 95.6% | 95.6% |
| Bill fields read correctly | 100.0% | 100.0% |
| Input-credit status correct | 100.0% | 100.0% |
| GST payable exact to the rupee, before any person | 100.0% | 100.0% |
| GST payable exact to the rupee, after people answered | 100.0% | 100.0% |
| Input-credit status correct, after people answered | 100.0% | 100.0% |
| Planted problems found, after people answered | 98.9% | 98.9% |
| Books balance | 100.0% | 100.0% |
| Partner checks pass | 100.0% | 100.0% |
| Signed off after people answered | 100.0% | 100.0% |
| Category questions, month 1 | 2.75 | 0.30 |
| Category questions, month 3 | 2.55 | 0.05 |
| Questions for people per client-month | 5.8 | 3.3 |
| ...for the firm reviewer | 2.7 | 0.2 |
| ...for the client | 2.3 | 2.3 |
| ...for the partner | 0.8 | 0.8 |
| Seconds per client-month | 0.15 | 0.02 |
| Audit chain intact | yes | yes |

Planted problems by type (found / planted):

| Type | Without learning | Munshi (learns from answers) |
|---|---:|---:|
| BLOCKED_ITC | 31 / 31 | 31 / 31 |
| DUPLICATE_BILL | 26 / 26 | 26 / 26 |
| INVALID_GSTIN | 21 / 21 | 21 / 21 |
| MISSING_BILL | 25 / 25 | 25 / 25 |
| NOT_IN_GSTR2B | 31 / 31 | 31 / 31 |
| PERSONAL_EXPENSE | 26 / 26 | 26 / 26 |
| SHORT_PAYMENT | 45 / 48 | 45 / 48 |
| TDS_NOT_DEDUCTED | 46 / 46 | 46 / 46 |
| UNEXPLAINED_RECEIPT | 31 / 31 | 31 / 31 |
