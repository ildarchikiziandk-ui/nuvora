# Проверка AOSP-направления Nuvora OS 0.3

Дата: 29 ноября 2026. Хост: Linux x86_64, Java 21. Полная прошивка не собиралась.

## Проверено

* Android-приложение `pro.nuvora.os`, версия 0.3-dev, успешно собрано:
  AAPT2 35.0.0, Eclipse Java Compiler 3.40.0, D8, zipalign и apksigner.
  compile/target API 35, min API 16. Подпись итогового APK проверена.
* Опубликованная Nuvora 1.0.20 (`ru.nvra.app`) скачана из релиза владельца.
  SHA-256: `d8255d90e67d8f3ab7141160dd41f7e9c78ce6e06a4a9b6dfd6080f009fdc34a`.
  `apksigner verify` прошёл, min API 24 подтверждён из самого APK.
  SHA-256 сертификата издателя:
  `ea9dc9c78b0b54871cb1fcb76caa8178ba5b9c16cd581f851b68ed7b6ebc146f`.
* Контрольная сумма, пакет и версия Android предустановленного приложения
  проверены `tests/test_android_inputs.py`.
* Android behavior tests: Robolectric 4.14.1, SDK 35, native graphics.
  Проверяются загрузка настоящих шрифтов из собранного APK, отрисовка обеих тем,
  открытие системного выбора APK, необходимость пользовательского разрешения
  для источника установки, запрет записи и обхода пути в провайдере APK.
* Скриншоты созданы самим `HomeView` через Android Canvas в тестовой среде,
  с настоящими логотипом и шрифтами. Это не отдельная HTML-картинка и не снимок
  физического телефона. Персональные данные пользователей в тесты не включены.
* Перед добавлением папки `os/` в репозиторий выполнены его штатные проверки:
  `python -m pytest -q` — 261 passed. Код сайта не менялся.

## Что ещё не проверено

* Установка/запуск на физическом LG P700 и OnePlus PLK110.
* Полная цепочка установки стороннего APK на реальном устройстве, включая
  проверки OEM-установщика и успешное появление приложения в списке.
* Сборка продукта AOSP с `NuvoraHome` и `Nuvora` в system/product image.
* Загрузчик, ядро, драйверы, модем, звук, камера, GPU, автономность и сон.
* Удобство с TalkBack: Canvas-интерфейсу ещё нужны отдельные доступные элементы.
* Современные приложения на старой Android-базе LG. Одного `minSdk=16`
  у оболочки недостаточно для совместимости остальных приложений.

## Повторение Android-тестов

Сначала собрать оболочку командой `tools/build-android.sh`. Подготовить
зависимости Robolectric с помощью Maven (JDK, Android SDK и Python устанавливаются
отдельно; при необходимости используется стандартная настройка proxy Maven):

```sh
mvn -f tests/android/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies -DoutputDirectory="$PWD/build/test-libs"
export NUVORA_TEST_LIBS="$PWD/build/test-libs"
python3 tools/test-android.py
```

Robolectric может дополнительно загрузить инструментированный Android SDK из
Maven Central. Скрипт извлекает `classes.jar` из тестовых AndroidX AAR. При
запуске на Java 17/21 открывается только `java.io` для тестовой имитации
Android FileDescriptor. Это параметр тестового JVM-процесса, не настройка ОС.

Для проверки оригинального APK Nuvora:

```sh
python3 tools/prepare-nuvora.py
export NUVORA_BUILD_TOOLS="$ANDROID_HOME/build-tools/35.0.0"
python3 tests/test_android_inputs.py
```

## Первичные источники

* AOSP: https://source.android.com/docs/setup/about
* Архитектура: https://source.android.com/docs/core/architecture
* Продукты и Soong: https://source.android.com/docs/setup/create/new-device
* Package visibility: https://developer.android.com/training/package-visibility/declaring
* Системные intent установки: https://developer.android.com/reference/android/content/Intent#ACTION_INSTALL_PACKAGE
* Опубликованный APK: https://github.com/ildarchikiziandk-ui/nuvora/releases/tag/android-v1.0.20

Изменение 0.3: переработаны композиция домашнего экрана и его зоны нажатия.
Сборка, проверка подписи и все четыре Android-теста повторно пройдены.
Тестовый APK сохраняет сертификат разработки предыдущей версии 0.2.
