[app]
android.accept_sdk_license = True
android.skip_update = False
title = MedMap
package.name = medmap
package.domain = org.medmap
source.dir = .
source.include_exts = py,png,jpg,kv
version = 1.0
requirements = python3,kivy,requests
icon.filename = %(source.dir)s/icon.png
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_FINE_LOCATION,ACCESS_COARSE_LOCATION
android.api = 35
android.minapi = 23
android.archs = arm64-v8a,armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
