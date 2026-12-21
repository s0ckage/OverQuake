# OverQuake development rules

Read ARCHITECTURE.md and RELEASE-OPERATIONS.md before development. Check the affected module, packaging rules and existing tests. Update those documents and regression tests with each change to behaviour or dependencies. Fundamental architecture changes require explicit prior approval by the project owner.

Preserve input timing, frame pacing, prediction, compatibility, renderer selection and personal profiles. Use isolated test profiles. Never bundle locally imported game content. Preserve source, license and attribution for every component. Unclear rights block delivery.

Keep private infrastructure strictly separate. Never commit private endpoints, host configuration, operator names, credentials, remote access details, internal paths, logs, personal data or local deployment procedures. Review the entire proposed history, generated files, binaries and nested archives before release. Investigate and rotate any exposed credentials privately. Obtain owner approval before altering history.

Build jobs may prepare unsigned artifacts only. Test with disposable keys and isolated metadata. The owner alone authorizes official signatures, releases and production delivery. Never move a released tag or overwrite a published artifact.

## Independent desktop

Do not introduce launcher source, assets or third-party code from the former launcher into the distribution. Treat the desktop, GPL engine and GPL utilities as independent programs. Review LAUNCHER.md before changing any interface and keep its compatibility tests current.
