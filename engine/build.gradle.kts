// Pure Kotlin/JVM library: the chord + beat analysis engine.
// No Android dependencies, so it runs (and is unit-tested) on the PC too.
plugins {
    id("org.jetbrains.kotlin.jvm")
}

kotlin { jvmToolchain(17) }

val ortVersion = "1.22.0"

dependencies {
    // The Android app supplies onnxruntime-android (same Java API, same package).
    compileOnly("com.microsoft.onnxruntime:onnxruntime:$ortVersion")
    testImplementation("com.microsoft.onnxruntime:onnxruntime:$ortVersion")
    testImplementation(kotlin("test"))
}

tasks.test {
    useJUnitPlatform()
    maxHeapSize = "2g"
    systemProperty("assetsDir", rootProject.file("app/src/main/assets").absolutePath)
    systemProperty("referenceAudioDir", rootProject.file("reference/audio").absolutePath)
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
