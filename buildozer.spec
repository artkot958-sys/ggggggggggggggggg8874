[app]

title = Animate Studio
package.name = animatestudio
package.domain = org.animatestudio

source.dir = mobile
source.include_exts = py,png,jpg,kv,atlas

version = 1.0.0

requirements = python3,kivy,pillow

orientation = landscape
fullscreen = 0

icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/icon.png

android.api = 33
android.minapi = 21
android.ndk = 25b
android.build_tools = 34.0.0
android.compile_api = 33
android.archs = arm64-v8a, armeabi-v7a, x86_64
android.private_storage = True
android.allow_backup = True
android.gradle = True
android.skip_update = False
android.permissions = WRITE_EXTERNAL_STORAGE, READ_EXTERNAL_STORAGE

p4a.branch = master
p4a.source_dir = p4a-src

[buildozer]

log_level = 2
warn_on_root = 1
