#pragma once

namespace Features {
enum class Group { CoreUi, Dialogs, Network, Reading, Toolbar, HomeNav, DailySync, UkLocale };

bool enabled(Group group);
void set(Group group, bool value);
void log();
} // namespace Features
