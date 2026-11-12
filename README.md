## Problem

## Data source
https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-comprehensive-data.csv
https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-data.csv
https://www.cer-rec.gc.ca/open/incident/pipeline-incidents-data-dictionary.csv
I compared two CER incident files. Both describe the same 2034 incidents keyed by [Incident Number]. pipeline-incidents-data.csv has 16 columns, all populated in every row. pipeline-incidents-comprehensive-data.csv has 102 columns with not every cell populated with information, including detailed cause fields. I chose the pipeline-incidents-comprehensive-data.csv file because it has a unique incident ID ([Incident Number]), 4 date fields, approximately 20 category fields that represent groups, types, statuses, etc. The csv file has a total of 2034 rows excluding the header row. I chose this file because it replicates real data, in which it has missing values and more fields to validate, which exercises validation, NULL handling and reject reporting.
## Data model
![ER diagram](docs/er_diagram.drawio.png)
## How to run 