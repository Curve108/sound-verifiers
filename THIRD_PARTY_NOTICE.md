# Third-Party Materials Notice

The licenses in `LICENSE` and `LICENSE-DATA.md` apply only to rights held by
the paper's authors.

## 2021 Individual Travel Survey (not included)

The study uses the trips that start or end in Daejeon in the 2021 National
Passenger Origin-Destination Survey's Individual Travel Survey. The source
provider is the Korea Transport Database (KTDB), operated by the Korea
Transport Institute. No survey record is included in any form: no person,
trip, or leg table, and no model response that restates one. Readers obtain
the survey from KTDB.

Data request:
https://ktdb.go.kr/www/contents.do?key=202

Official catalog:
https://www.ktdb.go.kr/www/selectPbldataChargerWebList.do?key=12&searchClStepCode=101

KTDB copyright policy:
https://www.ktdb.go.kr/www/contents.do?key=154

The result tables in `outputs/reports/` hold aggregate counts and rates
computed from the survey.

## Administrative boundaries (not included)

`scripts/15_zone_polygon_audit.py` reads `HangJeongDong_ver20210701.geojson`
from https://github.com/vuski/admdongkor. That repository licenses its
boundary data under CC BY 4.0. The underlying boundaries come from Statistics
Korea's Statistical Geographic Information Service (SGIS), released under the
Korea Open Government License Type 1 (attribution), and the SGIS attribution
must be kept whenever the data are used or passed on. The file is not copied
here. The per-zone table `outputs/reports/zone_polygon_audit_zones_20261127.csv`
holds measurements computed from it (areas, radii, and distances), not the
boundaries themselves.

## Chicago taxi trips (not included)

`scripts/17_taxi_second_dataset.py` reads "Taxi Trips (2024-)" and
"Boundaries - Community Areas" from the City of Chicago Data Portal
(https://data.cityofchicago.org). Neither file, nor any table derived from
them, is included. Use of those data is governed by the portal's own terms.

## Model-generated responses (not included)

The repair experiment collected responses from the models named in the
paper, reached through OpenRouter: Llama 3.3 70B Instruct, Mistral Small 3.2
24B, Gemma 3 27B, Phi-4, Granite 4.1 8B, GPT-OSS 120B, and Qwen3 235B. The
responses restate respondents' travel diaries and are not included. The
aggregate tables computed from them are in `outputs/reports/`. Nothing here
licenses an underlying model, service, trademark, or other provider-owned
material.
