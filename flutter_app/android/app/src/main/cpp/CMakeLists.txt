cmake_minimum_required(VERSION 3.18)
project(wora_sensors C)
add_library(wora_sensors SHARED sensors.c)
target_link_libraries(wora_sensors android)
