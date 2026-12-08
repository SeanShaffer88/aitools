package com.aitools;

public final class App {
    public static void main(String[] args) {
        for (String a : args) {
            if ("--version".equals(a)) {
                System.out.println("win11-java-app 0.1.0 (windows-x64)");
                return;
            }
        }
        System.out.println("Hello Windows 11 x64 Java 21");
    }
}
