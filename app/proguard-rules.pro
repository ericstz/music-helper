# R8 rules for the release build (shrinks unused code; names are kept for readable stack traces).
-dontobfuscate

## NewPipeExtractor + Rhino (adapted from the NewPipe app's proguard-rules.pro)
-keep class org.schabi.newpipe.extractor.timeago.patterns.** { *; }
-keep class org.mozilla.javascript.* { *; }
-keep class org.mozilla.javascript.** { *; }
-keep class org.mozilla.javascript.engine.** { *; }
-keep class org.mozilla.classfile.ClassFileWriter
-dontwarn org.mozilla.javascript.JavaToJSONConverters
-dontwarn org.mozilla.javascript.tools.**
-keep class javax.script.** { *; }
-dontwarn javax.script.**
-keep class jdk.dynalink.** { *; }
-dontwarn jdk.dynalink.**
-keepclassmembers class * extends com.google.protobuf.GeneratedMessageLite { <fields>; }
-keepclassmembers class * implements java.io.Serializable {
    static final long serialVersionUID;
    !static !transient <fields>;
    private void writeObject(java.io.ObjectOutputStream);
    private void readObject(java.io.ObjectInputStream);
}
-keep class org.ocpsoft.prettytime.i18n.Resources* { *; }
-dontwarn javax.annotation.**
-dontwarn okhttp3.**
-dontwarn okio.**

## ONNX Runtime: Java classes are called from JNI
-keep class ai.onnxruntime.** { *; }

## Our serialized song records
-keep,includedescriptorclasses class musichelper.app.data.**$$serializer { *; }
-keepclassmembers class musichelper.app.data.** { *** Companion; }
-keepclasseswithmembers class musichelper.app.data.** { kotlinx.serialization.KSerializer serializer(...); }
