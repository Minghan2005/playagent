# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-04-05

### Added
- Agent instrumentation with `@record` decorator and `trace()` context manager.
- OpenAI and Anthropic drop-in adapters for automatic trace capture.
- Tool-call assertion DSL (`assert_trace`, matchers, fluent chaining).
- Failure taxonomy classifier with goal scoring helpers.
- Terminal-native CLI for trace viewing and aggregate reporting.
