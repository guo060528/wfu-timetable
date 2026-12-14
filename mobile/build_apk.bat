@echo off
REM Windows: Dart AOT cannot read non-ASCII paths. Mirror to an ASCII dir, build, then copy the APK back.
setlocal
set "JAVA_HOME=E:\jdk17"
set "ANDROID_HOME=E:\Android\Sdk"
set "ANDROID_SDK_ROOT=E:\Android\Sdk"
set "GRADLE_USER_HOME=E:\gradle-home"
set "PUB_HOSTED_URL=https://pub.flutter-io.cn"
set "FLUTTER_STORAGE_BASE_URL=https://storage.flutter-io.cn"
set "PATH=E:\flutter\bin;E:\jdk17\bin;%PATH%"
set "SRC=%~dp0"
if "%SRC:~-1%"=="\" set "SRC=%SRC:~0,-1%"
set "WORK=E:\wfu_build_src2"
if not exist "%WORK%" mkdir "%WORK%"
robocopy "%SRC%" "%WORK%" /MIR /XD build .dart_tool release .gradle /XF *.apk /NFL /NDL /NJH /NJS /NC /NS >nul
cd /d "%WORK%"
call flutter pub get
call flutter build apk --release
if errorlevel 1 goto :fail
if not exist "%SRC%\release" mkdir "%SRC%\release"
copy /Y "%WORK%\build\app\outputs\flutter-apk\app-release.apk" "%SRC%\release\wfu_timetable.apk" >nul
echo.
echo APK: %SRC%\release\wfu_timetable.apk
goto :eof
:fail
echo Build failed.
exit /b 1