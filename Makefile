CXX ?= g++
CXXFLAGS ?= -std=c++20 -O3 -Wall -Wextra -Wpedantic
CORE = src/optimizer.cpp src/filter.cpp src/audit.cpp
HEADER = include/slewspan.hpp

.PHONY: all test sanitize
all: build/slewspan

build:
	mkdir -p build

build/slewspan: $(CORE) src/main.cpp $(HEADER) | build
	$(CXX) $(CXXFLAGS) -Iinclude $(CORE) src/main.cpp -o $@

build/check: $(CORE) tests/check.cpp $(HEADER) | build
	$(CXX) $(CXXFLAGS) -Iinclude $(CORE) tests/check.cpp -o $@

build/pilot: src/filter.cpp study/pilot.cpp $(HEADER) | build
	$(CXX) $(CXXFLAGS) -Iinclude src/filter.cpp study/pilot.cpp -o $@

build/scaling: src/filter.cpp src/optimizer.cpp study/scaling.cpp $(HEADER) | build
	$(CXX) $(CXXFLAGS) -Iinclude src/filter.cpp src/optimizer.cpp study/scaling.cpp -o $@

test: build/check build/slewspan
	./build/check
	python3 tests/cli.py

sanitize: | build
	$(CXX) -std=c++20 -g -O1 -no-pie -fsanitize=address,undefined -fno-omit-frame-pointer -Iinclude $(CORE) tests/check.cpp -o build/sanitize
	./build/sanitize
