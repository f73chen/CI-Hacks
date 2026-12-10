# GEMINI data overview (partial text copy)

Partial text copy, for code, of the GEMINI Data Overview provided in HDN for the heart-attack track. It keeps only what the Stage 1 code needs: the task sentence, what an absent record means, the partition table, the ID and join rules, and each table's column names, types, and keys. Transcribed on Dec 10, 2026 from the copy in Grace's prep folder, which came from HDN. Pending HDN check: nobody has compared it with the files in HDN yet. If this copy and the HDN copy differ, the HDN copy wins. [stage1/config.py](../../stage1/config.py) holds the same schema as `HEART_SCHEMA`.

Left out: the background paragraphs on MI, troponin, and ECGs, the rest of the paragraph on missing records, and the column descriptions, except where a description gives a type, a range, or a rule the code uses.

---

## Task

> The task is to identify encounters in which an acute myocardial infarction (MI), or heart attack, was present at presentation, using information available during the first six hours.

> The `label` column indicates the outcome to predict; it is not defined by a single test result.

## Missing records

> Not every patient has every test or finding recorded. An absent record does not necessarily mean a normal result or an absent symptom.

## Partitions

> Each partition contains eight clinical tables. Training and validation also include outcome labels; test labels are held by the organizers.

| Partition | Encounters | Labels available to participants |
|---|---:|---|
| Train | 9,000 | Yes |
| Validation | 3,000 | Yes |
| Test | 3,000 | No |

## IDs and joins

> Keep `encounter_num`, `lab_id` and `order_id` as text. Join clinical tables using `encounter_num` within the same partition. The literal `NA` marks a missing income quintile.

## Schema

Types are as given in the overview. The last column keeps only a range or rule from a description.

### `encounters.csv`

Primary key is `encounter_num`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `hospital_num` | Integer category | 1 through 5 |
| `presentation_time` | UTC timestamp | Time of hospital presentation and start of the six-hour observation window |
| `age` | Integer | Age at presentation in years |
| `sex` | Category | `F` or `M` |
| `income_quintile` | Ordinal integer | 1 lowest through 5 highest |

### `comorbidities.csv`

Primary key is `(encounter_num, comorbidity)`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `comorbidity` | Category | |

### `labs.csv`

Primary key is `lab_id`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `lab_id` | Text | |
| `test_name` | Category | |
| `value` | Numeric | Reported result in the corresponding `unit` |
| `unit` | Category | |
| `collection_time` | UTC timestamp | Specimen collection time |
| `result_available_time` | No type given | Time the result became available for clinical use. |

### `vitals.csv`

Primary key is `(encounter_num, measurement_time, vital_type)`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `measurement_time` | UTC timestamp | |
| `vital_type` | Category | |
| `value` | Numeric | Measured value in the corresponding `unit` |
| `unit` | Category | |

### `imaging.csv`

Primary key is `order_id`. Each row describes an order, not an imaging result.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `order_id` | Text | |
| `modality` | Category | |
| `order_time` | UTC timestamp | |

### `ecg.csv`

Primary key is `encounter_num`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `performed_date_time` | UTC timestamp | |
| `rhythm` | Category | |
| `st_segment` | Category | |
| `t_wave` | Category | |
| `q_wave` | Category | |
| `affected_region` | Category | |
| `conduction_abnormality` | Category | |

### `admission_reasons.csv`

Primary key is `(encounter_num, admission_reason)`. Row order does not indicate priority.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `admission_reason` | Category | |

### `presenting_complaint.csv`

Primary key is `encounter_num`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `complaint_text` | Text | Free-text admission note |

### `labels.csv` (training and validation)

Primary key is `encounter_num`.

| Column | Type | Range or rule |
|---|---|---|
| `encounter_num` | Text | |
| `label` | Binary integer | `1` for acute myocardial infarction present at presentation, `0` otherwise |
