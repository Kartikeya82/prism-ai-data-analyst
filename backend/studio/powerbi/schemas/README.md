# Microsoft's published Power BI schemas (pinned)

Copied unchanged from https://github.com/microsoft/json-schemas (MIT licence, `LICENSE` here),
commit `9466033818aa238128c918ea1082d5421a2d92d8` (14 Dec 2026). `package.validate` checks every JSON
file of an export against them before the zip is returned.

| File | Schema | Version |
|---|---|---|
| `.pbip` | pbip/pbipProperties | 1.0.0 |
| `definition.pbir` | report/definitionProperties | 2.0.0 |
| `definition.pbism` | semanticModel/definitionProperties | 1.0.0 |
| `report.json` | report/definition/report | 3.3.0 |
| `version.json` | report/definition/versionMetadata | 1.0.0 |
| `pages.json` | report/definition/pagesMetadata | 1.1.0 |
| `page.json` | report/definition/page | 2.1.0 |
| `visual.json` | report/definition/visualContainer | 2.9.0 (with visualConfiguration 2.3.0, filterConfiguration 1.3.0, formattingObjectDefinitions 1.5.0, semanticQuery 1.4.0) |

Versions are those of Microsoft's May 2026 release, older than the newest published, so that any
Power BI Desktop from then on reads them. Pinned against Power BI Desktop 2.161.732.0 (Microsoft Store).
TMDL has no published JSON schema: its files are checked for structure only.
