#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QSaveFile>

#include <NickelHook.h>

#include "files.h"
#include "install.h"

auto const registerResources = [] { Q_INIT_RESOURCE(nickelstorygraph); };

namespace {
bool ready = false;

auto const sameContent = [](QString const &target, QByteArray const &data) {
  QFile existing(target);
  if (existing.size() != data.size() || !existing.open(QIODevice::ReadOnly)) {
    return false;
  }
  return QCryptographicHash::hash(existing.readAll(), QCryptographicHash::Sha256) ==
         QCryptographicHash::hash(data, QCryptographicHash::Sha256);
};

auto const installFile = [](char const *resource, char const *target, QFileDevice::Permissions permissions) {
  QFile source(resource);
  if (!source.open(QIODevice::ReadOnly)) {
    nh_log("Install: cannot open resource %s", resource);
    return false;
  }
  QByteArray const data = source.readAll();

  if (sameContent(target, data)) {
    nh_log("Install: %s is up to date", target);
  } else {
    QSaveFile out(target);
    if (!out.open(QIODevice::WriteOnly) || out.write(data) != data.size() || !out.commit()) {
      nh_log("Install: cannot write %s: %s", target, qPrintable(out.errorString()));
      return false;
    }
    nh_log("Install: wrote %s (%lld bytes)", target, static_cast<long long>(data.size()));
  }

  if (!QFile::setPermissions(target, permissions)) {
    nh_log("Install: cannot set permissions on %s", target);
  }
  return true;
};
} // namespace

namespace Install {
bool run() {
  registerResources();

  if (!QDir().mkpath(Files::adds_directory)) {
    nh_log("Install: cannot create %s", Files::adds_directory);
    ready = false;
    return false;
  }

  auto const readable = QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ReadGroup | QFileDevice::ReadOther;
  auto const executable = readable | QFileDevice::ExeOwner | QFileDevice::ExeGroup | QFileDevice::ExeOther;

  installFile(Files::payload_config_example, Files::config_example, readable);
  bool const cliWritten = installFile(Files::payload_cli, Files::cli, executable);

  ready = cliWritten && QFileInfo(Files::cli).isExecutable();
  nh_log("Install: cliReady=%s", ready ? "true" : "false");
  return ready;
}

bool cliReady() { return ready; }
} // namespace Install
