# Changelog

## 1.1.1

* Fixed the temporary ID description, where two files disagreed: `setID` from a temporary ID sends the held data under the new ID and does not merge. Entering temporary mode removes consent.
* Added `content` to the consent features, and the iOS call that enters temporary mode.
* Removed the repeated logout rules and server limits from the reference files; `SKILL.md` has both.

## 1.1.0

* !! Breaking change !! The tracking plan now goes to `.countly/implementation-plan.json`, the file the Countly MCP server also uses, instead of `TRACKING.md`. `references/implementation-plan.md` describes the format, and a connected Countly MCP server's `plan_implementation` command writes the same file.
* The SDK docs reference now points to https://github.com/Countly/countly-sdk-documentation, a Markdown copy of the help center that agents can read, with the order in which to read its pages.
* Added "When Countly sources disagree": server facts come from a connected Countly MCP server, the SDK version from the app's build files, steps and checks from this skill, and exact calls from the SDK documentation for the app's version.
* Fixed the iOS examples: the handled-exception example uses `recordException:`, because iOS SDK 26.8.0 removed `recordHandledException:`, and the user name example uses `userProfile().setProperty` instead of the deprecated `Countly.user()`.
* Corrected the Web user property note: Web SDK 25.4.4 and later also send waiting changes before the next event or session request; `Countly.userData.save()` is required only before 25.4.4.

## 1.0.0

* Initial release.
