cmake_minimum_required(VERSION 3.20)

project(NESE_National_Energy_Systems_Simulation_Environment
    VERSION 0.3.0
    DESCRIPTION "Scenario-driven national electricity-system simulation toolkit"
    LANGUAGES CXX
)

include(CTest)

add_executable(nese-cpp main.cpp)
target_compile_features(nese-cpp PRIVATE cxx_std_17)

if(MSVC)
    target_compile_options(nese-cpp PRIVATE /W4 /permissive-)
else()
    target_compile_options(nese-cpp PRIVATE -Wall -Wextra -Wpedantic -Wconversion)
endif()

if(BUILD_TESTING)
    add_test(NAME cpp-reference-self-test COMMAND nese-cpp --self-test)
endif()
