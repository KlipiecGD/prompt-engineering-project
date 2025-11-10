# Performance Comparison

## Generation Time Comparison

### Companies Schema

|  | No prompt, default 5 rows | | "Create 3 rows for each table" | |
|---|---|---|---|---|
| **Approach** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 32.21 | 1 | 21.22 | 1 |
| function calling | 36.57 | 2 | 13.41 | 1 |
| sql function calling | 16.38 | 1 | 11.29 | 1 |

### Library Schema

|  | No prompt, default 5 rows | | "Create 3 rows for each table" | |
|---|---|---|---|---|
| **Approach** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 53.12 | 2 | 44.32 | 2 |
| function calling | x | x | x | x |
| sql function calling | 41.04 | 2 | 34.49 | 2 |

### Restaurant Schema

|  | No prompt, default 5 rows | | "Create 3 rows for each table" | |
|---|---|---|---|---|
| **Approach** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 27.93 | 1 | 16.11 | 1 |
| function calling | 39.56 | 2 | 14.5 | 1 |
| sql function calling | 27.7 | 1 | 11.43 | 1 |

## Modification Time Comparison

### Companies Schema

| Test Type | "Add 5 new records in ..." | | "Delete 2 records in ..." (With dependency to other table) | | "Change ... where id = ..." | |
|---|---|---|---|---|---|---|
| | **Time** | **Number of iterations** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 4.25 | 1 | 9.12 | 1 | 5.81 | 1 |
| function calling | 4.46 | 1 | 12.23 | 1 | 3.91 | 1 |
| sql function calling | 2.6 | 2 | 4.13 | 1 | 2.15 | 1 |

### Library Schema

|  | "Add 5 new records in ..." | | "Delete 2 records in ..." (With dependency to other table) | | "Change ... where id = ..." | |
|---|---|---|---|---|---|---|
| **Approach** | **Time** | **Number of iterations** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 4.42 | 1 | 3.47 | 1 | 4.12 | 1 |
| function calling | x | x | x | x | x | x |
| sql function calling | 12.03 | 2 | 3.72 | 1 | 2.144 | 1 |

### Restaurant Schema

|  | "Add 5 new records in ..." | | "Delete 2 records in ..." (With dependency to other table) | | "Change ... where id = ..." | |
|---|---|---|---|---|---|---|
| **Approach** | **Time** | **Number of iterations** | **Time** | **Number of iterations** | **Time** | **Number of iterations** |
| simple validation | 4.23 | 1 | 3.72 | 1 | 3.97 | 1 |
| function calling | 4.12 | 1 | 6.95 | 1 | 6.12 | 1 |
| sql function calling | 3.03 | 1 | 2.75 | 1 | 1.82 | 1 |