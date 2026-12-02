NH_QT_MAJOR := 6

include ./NickelHook/NickelHook.mk

RCC = rcc -name nickelstorygraph

override LIBRARY  := libstorygraph.so
override SOURCES  += $(wildcard src/*.cc src/**/*.cc)
override CFLAGS   += -Wall -Wextra -Werror -Wno-missing-field-initializers -fvisibility=hidden
override CXXFLAGS += -Wall -Wextra -Werror -Wno-missing-field-initializers -isystemminiz -fvisibility=hidden -fvisibility-inlines-hidden
override PKGCONF  += Qt6Widgets Qt6Network
override MOCS     += $(wildcard src/*.h src/**/*.h)
override QRCS     += res/nickelstorygraph.qrc

include ./NickelHook/NickelHook.mk

res/nickelstorygraph.rcc: $(addprefix res/,$(shell sed -n 's:.*<file>\(.*\)</file>.*:\1:p' res/nickelstorygraph.qrc))

override SKIPCONFIGURE += strip
strip:
	$(STRIP) --strip-unneeded $(LIBRARY)
.PHONY: strip
