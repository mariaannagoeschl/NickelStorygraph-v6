#include <QStringList>

#include <NickelHook.h>

#include "features.h"

namespace {
bool state[8] = {};

auto const slot = [](Features::Group group) { return static_cast<int>(group); };

auto const name = [](Features::Group group) {
  switch (group) {
  case Features::Group::CoreUi:
    return "coreUi";
  case Features::Group::Dialogs:
    return "dialogs";
  case Features::Group::Network:
    return "network";
  case Features::Group::Reading:
    return "reading";
  case Features::Group::Toolbar:
    return "toolbar";
  case Features::Group::HomeNav:
    return "homeNav";
  case Features::Group::DailySync:
    return "dailySync";
  case Features::Group::UkLocale:
    return "ukLocale";
  }
  return "unknown";
};
} // namespace

namespace Features {
bool enabled(Group group) { return state[slot(group)]; }

void set(Group group, bool value) { state[slot(group)] = value; }

void log() {
  QStringList parts;
  for (int i = 0; i < 8; i++) {
    auto const group = static_cast<Group>(i);
    parts << QString("%1=%2").arg(name(group), enabled(group) ? "on" : "off");
  }
  nh_log("features: %s", qPrintable(parts.join(' ')));
}
} // namespace Features
