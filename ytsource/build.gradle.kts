// Pure Kotlin/JVM library: resolve a YouTube link to an audio stream and download it.
// Has a small CLI (`gradlew :ytsource:run --args="<url> <out-file>"`) for testing on the PC.
plugins {
    id("org.jetbrains.kotlin.jvm")
    application
}

kotlin { jvmToolchain(17) }

dependencies {
    api("com.github.TeamNewPipe:NewPipeExtractor:v0.27.1")
    api("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.9.0")
}

application {
    mainClass.set("musichelper.ytsource.CliKt")
}
