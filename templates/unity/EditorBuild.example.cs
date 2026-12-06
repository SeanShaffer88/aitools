// Unity batch-mode build entry point.
// Copy to: <project>/Assets/Editor/EditorBuild.cs
// Then run: tools/unity/unity-build.ps1 -ProjectPath <project> -BuildTarget Android
using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;

public static class EditorBuild
{
    public static void Build()
    {
        var scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
        var target = EditorUserBuildSettings.activeBuildTarget;
        var location = Environment.GetEnvironmentVariable("BUILD_OUTPUT")
            ?? $"build/{target.ToString().ToLower()}/game";

        var options = BuildOptions.None;
        var report = BuildPipeline.BuildPlayer(scenes, location, target, options);
        if (report.summary.result != BuildResult.Succeeded)
        {
            throw new Exception($"Build failed: {report.summary.result} ({report.summary.totalErrors} errors)");
        }
        UnityEngine.Debug.Log($"Build OK -> {location}");
    }
}
