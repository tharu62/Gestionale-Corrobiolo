# Gestionale Carrobiolo — CI/CD Pipeline

This repository hosts a desktop management application written for the second
assignment of the Software Development Process course, together with the
GitLab CI/CD pipeline built around it. The application, which was developed from
scratch by the group, is an "academic" version of the app for for which 
requirements were found during assignment 1; the pipeline is the actual subject 
of the assignment.

**Repository:** https://gitlab.com/DreamTeam62048/2026_assignment2_Gestionale-Carrobiolo

## Group members

- Casoni, Giorgio
- Edirisinghe Mudiyanselage, Deshan Tharindu Edirisinghe
- Fumagalli, Andrea

## The application

A single-station management system for a restaurant checkout, covering three
functional areas: ingredient warehouse, menu with dish recipes, and orders
with automatic deduction of ingredients when an order is sent.

- **Language and stack:** Python 3.11+, Tkinter for the graphical interface,
  SQLite for storage. No runtime dependencies outside the standard library.
- **CRUD operations:** ingredients, dishes with their recipes, and orders can
  each be created, read, updated and deleted through the interface.
- **Scope:** one workstation, one user, no network, no authentication.
- **Architecture:** four layers: `domain` (entities and pure rules),
  `services` (use cases), `persistence` (connection and repositories),
  `ui` (window, tabs and widgets). The domain layer imports neither the
  database nor the interface, which is what makes most of the test suite
  runnable without a display.

Local installation and run:

    pip install -e .
    gestionale --seed-demo

## Pipeline structure

`.gitlab-ci.yml` contains only the stage list, the settings shared by all
jobs and the `include` directives. Each stage lives in its own file under
`jobs/`, so that multiple people can work in parallel. Every job file is commented 
step by step.

| Stage | File | Status |
|---|---|---|
| build | `jobs/build.yml` | implemented |
| verify (static) | `jobs/static_verify.yml` | implemented |
| verify (dynamic) | `jobs/dynamic_verify.yml` | implemented |
| test | `jobs/test.yml` | implemented |
| package | `jobs/package.yml` | implemented |
| release | `jobs/release.yml` | implemented |
| docs | `jobs/docs.yml` | implemented |
| deploy | `jobs/deploy.yml` | implemented (optional) |


## Stages

### Build

Resolves the dependencies and compiles the code. It installs the application
requirements (`requirements.txt`) and the pipeline tools
(`requirements-dev.txt`), then installs the package itself in editable mode,
which verifies that the declaration in `pyproject.toml` is consistent and the
package is installable, and byte-compiles the sources to catch syntax errors
before any later stage runs. It produces no artifact: every job runs in a
fresh container and reinstalls what it needs, which is fast because the
packages downloaded here are stored in the shared pip cache.

### Verify

Static and dynamic analysis run as two separate jobs in the same stage, and
therefore in parallel.

**Static analysis** inspects the source code without running it (therefore it 
doesn't rely on dependencies), using the two tools suggested for Python. 
Bandit scans `src/` for security issues and writes `bandit-report.json`; 
Prospector checks style, errors and complexity at medium strictness, prints 
the result in the job log on terminal and writes `prospector-report.json`.
Bandit runs first, so its report exists even if Prospector fails, and both
reports are kept as artifacts whether the job passes or fails.

**Dynamic analysis** observes the program while it actually runs, in a single
job that runs the whole test suite once, GUI tests included, on a virtual
display (Xvfb). Three checks are active during that same run. Coverage.py
records which lines and branches of the application are actually executed:
this is dynamic analysis because it measures the program's real behaviour, not
its source. It shows which parts of the code the tests never reach (today
mainly the interface tabs), and the job fails if total coverage drops below
65%, so a change that leaves new code untested is
caught. The interpreter runs in development mode (`-X dev`), which adds
runtime checks such as resources left open, and every warning is turned into
an error (`-W error`). After the suite, the job starts the real application
with demo data under the same settings: the window stays open, so a
15-second timeout closes it, and any other exit code or a match for `Traceback` or `ERROR` in the
application log fails the job. So the job does not only check that the
application starts.

The test stage runs the tests again, but for a different purpose: it reports
each kind of test separately and measures real execution times in the
benchmarks, which are disabled during the instrumented run because coverage
would distort them. Running the suite once in verify, instead of once per
check, avoids duplicated executions inside the stage.

### Test

Runs the test suite as four independent jobs in the same stage, which GitLab
executes in parallel: unit tests on the pure domain rules, integration tests
of services and repositories against a real SQLite database, smoke tests that
build the Tkinter window under a virtual display, and performance tests. Each
job publishes a JUnit report, so every test appears with its outcome and
duration in the pipeline's Tests tab.

The performance job uses pytest-benchmark: each operation is repeated many
times and the plugin reports minimum, median, mean and standard deviation.
The thresholds asserted inside the tests are deliberately loose, so the job
fails on a real regression rather than on the normal variability of a shared
runner. The full statistics are saved as a downloadable artifact.

### Package

Generates the package ready to be released, using setuptools through
`python -m build`: a source archive and a built distribution (wheel) in
`dist/`. The artifacts are then verified:

- `twine check` validates the package metadata, so that an invalid package is
  caught here instead of being rejected later by the registry;
- the wheel is installed into a separate virtual environment and the
  `gestionale` entry point is invoked with `--version`, which proves the
  package is usable once installed;
- the presence of `persistence/schema.sql` inside the installed package is
  asserted, because the application creates its database from that file: a
  wheel without it installs cleanly and then fails during the first run.

The resulting `dist/` directory is published as an artifact with a 30-day expiry and consumed by
the release stage.

### Release

Makes the package available for download by publishing the two artifacts
produced by `package` with twine. The assignment suggests PyPI; we publish to
the project's own PyPI package registry on GitLab instead, which serves the
same purpose for a course project while keeping a work-in-progress package
off the public index. Authentication uses the job token GitLab provides
automatically, so no credentials are stored in the repository.

The stage deliberately does not rebuild anything: it uploads exactly the
files that `package` verified. The registry refuses a version that already
exists, so the version in `src/gestionale/__init__.py` is incremented before
each release.

Once published, the package can be installed from the registry with pip:

    pip install gestionale --no-deps \
      --index-url https://<token_name>:<token>@gitlab.com/api/v4/projects/<project_id>/packages/pypi/simple

### Docs

Generates and publishes the documentation as a static site built with MkDocs
and deployed to GitLab Pages. The site combines pages written by hand in
Markdown (an introduction, a usage guide and the architectural decisions)
with an API reference generated from the docstrings in the sources by
mkdocstrings. The build runs in strict mode, so a broken reference or a page
missing from the navigation fails the job instead of silently publishing
incomplete documentation.

**Published documentation:** <https://2026-assignment2-dreamteam-f6f0e0.gitlab.io/>

### Deploy

Deploys the released package to the field: the job connects over SSH to a
virtual machine, installs from the project's package registry the exact
version that the release stage has just published, and verifies it on the
target machine in two steps. Firstly, the installed entry point is invoked and
its reported version is compared with the expected one, which rules out a
stale copy left on the machine. Then the application is actually started under
a virtual display: the window opens and stays open, so a timeout closes it
after fifteen seconds and the job treats that as success, while any other exit
code fails the deployment.

The target is parameterised through three protected CI/CD variables: host,
user and a dedicated SSH private key, with only the key stored as a File variable so that the
machine can be replaced without changing the pipeline. Authentication against
the package registry uses the job token, which is valid only while the job
runs.

## Artifact Summary

| Stage | File | Artifacts |
|---|---|---|
| build | `jobs/build.yml` | `none` |
| verify (static) | `jobs/static_verify.yml` | `bandit-report.json` `prospector-report.json` |
| verify (dynamic) | `jobs/dynamic_verify.yml` | `coverage.xml` `app.log` |
| test | `jobs/test.yml` | `report-unit.xml` `report-integration.xml` `report-gui.xml` `report-performance.xml` `benchmark.json` |
| package | `jobs/package.yml` | `dist/` (sdist and wheel) |
| release | `jobs/release.yml` | `none` |
| docs | `jobs/docs.yml` | `public/` (static site on GitLab Pages) |
| deploy | `jobs/deploy.yml` | `none` |

## Jobs Sequence and Parallel Workflow

```text
build_job
  +-- static_verification_job --+
  +-- dynamic_analysis ---------+
  +-- test_unit ----------------+
  +-- test_integration ---------+--> package_job
  +-- test_gui -----------------+         |
  +-- test_performance ---------+         v
  |                                release_job (manual, blocking)
  +-- docs_job (main only)                |
                                          v
                                   deploy_job (manual, optional)
```

| Branch | Automatic stages on push |
|---|---|
| `dev` | Build, verify, test |
| `release` | Build, verify, test, package |
| `main` | Build, verify, test, package, docs |

## Design decisions

The pipeline runs only on the three branches listed above.

**Release and deploy.** The diagram shows a release pipeline started from
the GitLab UI on `main` with `RUN_RELEASE=true`. Only these pipelines include
a blocking manual release and an optional manual deploy after release succeeds.
Ordinary pushes never wait for either job.

**Job dependencies.** Jobs declare `needs` only where a real dependency
exists: verify and test start as soon as build succeeds and run in parallel
with each other, package waits for all of them, release consumes the artifact
produced by package, and deploy installs what release has published. The
diagram above shows the resulting phases.

**Split configuration.** Keeping one file per stage under `jobs/` means each
member owns their own files. The shared file defines reusable branch rules that
jobs inherit through `extends`.

**Global pip cache.** All jobs except deploy share a pip cache defined once in
`.gitlab-ci.yml`. `PIP_CACHE_DIR` points inside the project directory, because
GitLab can only cache paths under the build directory, and the cache stores
that folder (`.pip-cache/`). The cache key is computed from the content of
`requirements-dev.txt` and `requirements-test.txt`, which lists the test tools
used by both dynamic analysis and the test jobs. The application has no external
runtime dependencies, so the empty `requirements.txt` is excluded.

Only `build_job` uses `pull-push` to populate the cache. Other jobs that use
the cache restore it with `pull` to avoid concurrent uploads. Deploy installs
the package on the VM, so it does not need the runner cache.

**GUI tests run in CI under a virtual display.** The application builds a
Tkinter window and the runners have no screen, so the jobs that need one
install Xvfb and run the test session through `xvfb-run`. This is what allows
the smoke tests of the main window, and the real startup of the application in
the dynamic analysis, to run inside the pipeline instead of being left to each
developer's machine.

**Documentation is generated statically.** mkdocstrings reads the sources
through static analysis rather than importing the modules, so the docs stage
needs neither the package installed nor Tkinter available, and uses no
artifact from other stages. It still waits for the build job, so that
documentation is never published to GitLab Pages for a commit that does not
build.

**Deploy stage implemented.** The Deploy is optional for groups of up to three 
members, but we implemented it anyway. The job connects over SSH to a VM, installs 
the version just published by the release stage and checks that the application 
starts. It runs only on request and needs `release_job`, so a machine is never 
updated with an unpublished package. Host, user and private key come from CI/CD 
variables, so no secret is stored in the repository.