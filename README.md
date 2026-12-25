# FOUNDRY Calculator · Experimental Update 5

This fork of [erkle64's calculator](https://github.com/erkle64/Foundry-Calculator) builds on [MadMerlyn's contributions](https://github.com/erkle64/Foundry-Calculator/pull/9) and the original [Factorio Calculator](https://kirkmcdonald.github.io/calc.html).

The default recipe set uses Steam build 27308550 (0.6.0.29665). Search in English or Russian. Older recipe sets are available under Settings. One Assembler I produces 12 Circuit Boards per minute. Greenhouse rates include seed reuse. Rare outputs are long-run averages. Xeno-Crystals can also be supplied externally. Blast furnace modes display material flows only.

To refresh this version, run Python 3.11+ with PyYAML installed and pass the Steam game directory to `python import_update5.py "path/to/FOUNDRY"`. The importer uses local templates and the Russian translation catalog, keeping upstream groups and the experimental icon atlas. Review the version check, new icons, machine categories and tier rules before porting it to a new build.

## Running locally

The calculator consists entirely of static files (HTML, JS, CSS), and may be run locally using any HTTP server. If you have Python 3 installed, you can start a simple development server on port 8000 with:

```text
$ python3 -m http.server 8000
```
