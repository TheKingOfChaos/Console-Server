# Rules for working in this repository

## Keep the documentation up to date

**A change is not finished until every README, guide and diagram that describes it is right again.** Do this in the same piece of work and the same
commit, without being asked. This counts for boards, firmware, Pi software, Ansible, LibreNMS and tools.

After each change:

1. **Search for what changed.** `git grep` the old value, name, part number, size, pin, register, command and file name in the whole repository, also in
   `.py`, `.excalidraw` and `.svg` files. Correct every place that describes the present state.
2. **Look at the other products.** Console Server 32 is made from the 48, and Power Switch 32 from the 16. They share firmware, and the Pi guides cover all of them.
3. **Update what the table names.**
4. **Check**, see below.
5. **Say in the answer** which documents and diagrams were updated, and what could not be updated and why.

| Changed | Update |
|---|---|
| Board: parts, connectors, size, layout | the product's `README.md` and `docs/` (hardware or wiring, reference, design, build, ordering, troubleshooting). Run its scripts for `docs/parts.md`, maps, schematic PDF, order files, parts list, 3D files and pictures: see the product's `docs/development.md` |
| Price, parts or size | `python3 tools/board_cost.py --write`. The board sizes are in the script |
| Firmware | the firmware README (registers, version), reference, user manual, troubleshooting, `docs/testing.md`, the version in each product's Status table |
| Pi software, web pages | `pi/README.md`, `docs/pi-*.md`, and the pictures of the web pages if they look different |
| Ansible, LibreNMS, SNMP | their `README.md`, `docs/pi-ansible.md`, `docs/librenms.md` |
| How parts are connected, a sequence or a rule | the diagrams, see below |
| New product, folder or document | front page `README.md`, `docs/README.md`, `docs/diagrams/README.md`. A new product gets the same set of documents as the others |
| Something was tested or built | the Status table of the product, `docs/testing.md` |
| Anything a user notices | `CHANGELOG.md`, under today's date |

Leave alone: old entries in `CHANGELOG.md`, `docs/superpowers/`, and the frozen `console-server-16/rev-B/`. They describe the past.

### Diagrams

- Change `docs/diagrams/make_diagrams.py`, never the `.excalidraw` or `.svg` files by hand: the script overwrites them.
- Then run `make_diagrams.py` and `render.py` ([how](docs/diagrams/README.md#changing-a-diagram)), and **look at each changed picture**.
- Maps, pinouts and wiring pictures come from the scripts in the product's `tools/`.

### Check

- `python3 tools/check_links.py` must find no broken links.
- Numbers in the text must come from the files or from a test that was run, not from memory. Write clearly what is calculated and what is not tested.

### Releases

The [releases](https://github.com/TheKingOfChaos/Console-Server/releases) hold copies of order files, 3D files, schematics and firmware. When one of these changes, say
that the release is out of date and offer to update it. Do not move tags.

## Style of the documents

Simple English, short sentences, tables for facts. Follow the structure of the other guides.
