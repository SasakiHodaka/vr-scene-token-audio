using System;
using NUnit.Framework;
using SceneTokenAudio.Capture;
using UnityEngine;

public sealed class SceneTokenWorkSupportMessageTests
{
    [Test]
    public void GuidanceRequiresFreshSessionBoundEvidenceAndPositions()
    {
        var now = DateTimeOffset.UtcNow;
        var message = new SceneTokenWorkSupportView.Message
        {
            schema = "scene-token-work-support/1", session_id = "current", clock_id = "current/unity-monotonic",
            support_id = "test-support", status = "guide", created_utc = now.ToString("o"), sequence = 2,
            evidence_ids = new[] { "current/2" }, has_positions = true, target_position = Vector3.right
        };
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "current", now), Is.True);
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "earlier", now), Is.False);
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "current", now.AddSeconds(4)), Is.False);
        message.has_positions = false;
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "current", now), Is.False);
        message.status = "hold";
        Assert.That(SceneTokenWorkSupportView.IsCurrent(message, "current", now), Is.True);
    }
}
