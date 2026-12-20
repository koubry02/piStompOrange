// Off-phone check of the Board's lanes on a plain JVM (it draws PNGs with java.awt, which Android unit
// tests can't use). It compiles the app's own plain-Kotlin files: Models, DemoGraph, DemoPedal, ChainPlan, TonePlan.
plugins { id("org.jetbrains.kotlin.jvm") }

sourceSets["test"].kotlin {
    srcDir("../app/src/main/java")
    include("**/Models.kt", "**/DemoGraph.kt", "**/DemoPedal.kt", "**/ChainPlan.kt", "**/TonePlan.kt", "ChainTest.kt")
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}

tasks.test {
    systemProperty("java.awt.headless", "true")
    systemProperty("chain.out", layout.buildDirectory.dir("chain").get().asFile.path)
    testLogging { events("failed"); showStandardStreams = providers.gradleProperty("verbose").isPresent }
    outputs.upToDateWhen { false }
}
