# gemeinsam finanziert · Shared costs

[Deutsch](README.md) · [User guide](docs/GUIDE.md) · [Blueprint](docs/BLUEPRINT.md) · [Integration and operations](docs/OPERATIONS.md) · [Contributing](CONTRIBUTING.md)

A group wants to cover the cost of a venue, food or travel. Each person pledges the most they would contribute to each item. Once the actual cost is known, the app calculates individual shares. The group handles collection separately.

**Example.** A room costs €300. Pledges total €200. Two people offer additional guarantees of €180 and €20. The app allocates the remaining €100 in proportion to these guarantees. They contribute an extra €90 and €10. If regular pledges reach €300, both extra contributions drop to zero.

## Try it locally

Use Linux with Bash and Python 3.11 or later including venv and pip. Run the following in the extracted project directory. The first run installs dependencies.

```bash
./start.sh
```

Open [the local app in English](http://127.0.0.1:8000/?lang=en). Set up a fictional project and save your administrator link immediately. Create an item and an invitation. Open the invitation in a separate browser profile. See the [public overview](http://127.0.0.1:8000/uebersicht?lang=en) for comparison. Stop the app with Ctrl+C. The database persists. If the port is busy, try `./start.sh 8011`.

## For groups and platforms

- **One instance per project.** FastAPI, SQLite and one Uvicorn worker. A Docker Compose configuration is included. English and German work with or without JavaScript.
- **Platform integration.** Link to an independent instance or reuse the [pure Python calculation](gemeinsam_finanziert/engine.py) in your backend. For a separate implementation use the [design-independent blueprint](docs/BLUEPRINT.md) and [ten reference cases](docs/examples.json). There is no built-in SSO or webhook integration.
- **Limits.** Anyone with a personal link can access the corresponding entries. The UI cannot revoke links. Project titles, item titles and targets are public. Group totals appear after four positive pledges by default. Individual changes and guarantees may allow inferences. Database operators can read stored data.
- **Before use** complete setup privately and review HTTPS, secrets, logging and recovery in the [operations guide](docs/OPERATIONS.md). Start with a fresh instance. Changing versions can redistribute existing commitments.

## Contributing and provenance

[Changes](CHANGELOG.md) · [Tests and AI contributions](CONTRIBUTING.md) · [Agent guide](AGENTS.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Private reporting](SECURITY.md)

Concept by Thomas Heinrich. Based on the retreat prototype and [gemeinsam-finanziert on Codeberg](https://codeberg.org/ThomasHeinrich/gemeinsam-finanziert). Code and documentation were developed with Claude and Codex. The application itself requires no language model.

This edition's original code and documentation are [MIT licensed](LICENSE). Preserve the copyright and permission notices when reusing them. Fonts, icons and HTMX have [separate licenses](THIRD_PARTY.md).
