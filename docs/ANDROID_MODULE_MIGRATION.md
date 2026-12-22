# Android module migration

The original :app module and source tree remain unchanged. New Gradle modules are added alongside it:

- :core:shared — shared API client for bootstrap, pairing, login, refresh, logout, Player search, Admin device/audit operations and pairing invitations.
- :player — separate StreamCore Player Android application.
- :admin — separate StreamCore Admin Android application.
- :app — existing legacy application, retained during migration and not repurposed as either new product.

The modules use the existing API prefix /api from docs/REMOTE_AUTH_API.md. They do not assume an unimplemented /api/v1 route. Both new applications depend on :core:shared. NetBird is an OS-level network dependency; no VPN SDK or tunnel implementation is embedded in either APK.

## Build commands (not executed)
- gradlew :player:assembleDebug
- gradlew :admin:assembleDebug

These modules are initial integration scaffolds, not release-complete clients. Before release, implement secure credential storage with Android Keystore, stable per-install device IDs, refresh-on-401, complete pairing UX, Player browse/playback/history, Admin crawler/server controls, and tests for role enforcement. Retire the legacy :app only after feature parity and explicit migration approval.

No APK has been built or checked in.
