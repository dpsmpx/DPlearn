package io.github.dpsmpx.dplearn;

import static org.junit.Assert.*;

import android.content.Context;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class DeviceTest {
  @Test
  public void embeddedPythonExecutesRealCoreAndScenario() throws Exception {
    Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
    Engine engine = new Engine(context);
    engine.initialize();
    JSONObject snapshot = engine.request("snapshot", Engine.object("space", "pilot"));
    org.json.JSONArray competencies = snapshot.getJSONArray("competencies");
    assertEquals(16, competencies.length()); // 5 programming + 6 C++ + 5 AI development
    String planned = snapshot.getJSONArray("actions").getJSONObject(0).getString("competency");
    boolean plannedIsKnown = false;
    for (int i = 0; i < competencies.length(); i++) {
      if (planned.equals(competencies.getJSONObject(i).getString("id"))) {
        plannedIsKnown = true;
        break;
      }
    }
    assertTrue("Plan references a missing competency", plannedIsKnown);
    String scenario =
        engine
            .request("report", Engine.object("space", "pilot", "kind", "simulate"))
            .getString("text");
    // The packaged Bayes fixture is a one-step baseline with no mastery evidence.
    assertTrue("Synthetic scenario missing its anchored competency",
        scenario.contains("prob.bayes.s"));
    assertTrue("Synthetic scenario did not meet its expectations",
        scenario.contains("✓ все сбылись"));
    assertFalse("Synthetic scenario reported a failed expectation",
        scenario.contains("✗ "));
    JSONObject task =
        engine.request(
            "start",
            Engine.object(
                "space",
                "pilot",
                "item",
                "prog.vars.types",
                "confidence",
                80,
                "mode",
                "assessment",
                "support",
                "S3"));
    assertFalse(task.has("key"));
    assertFalse(task.has("answer"));
    JSONObject result =
        engine.request(
            "answer",
            Engine.object("space", "pilot", "token", task.getString("token"), "answer", "б"));
    assertEquals(100, result.getJSONObject("event").getInt("performance"));
    assertEquals(
        result.toString(),
        engine
            .request(
                "answer",
                Engine.object("space", "pilot", "token", task.getString("token"), "answer", "а"))
            .toString());
  }

  @Test
  public void nativeScreensOpenWithPackagedData() throws Exception {
    try (ActivityScenario<MainActivity> activity = ActivityScenario.launch(MainActivity.class)) {
      waitFor(activity, "Новый день.");
      click(activity, "Карта");
      waitFor(activity, "Всё связано");
      click(activity, "Практика");
      waitFor(activity, "Попробуй сам");
      click(activity, "Журнал");
      waitFor(activity, "Твои свидетельства");
      click(activity, "Ещё");
      waitFor(activity, "Больше возможностей");
      activity.recreate();
      waitFor(activity, "Больше возможностей");
    }
  }

  private static View find(View v, String text, boolean exact) {
    if (v instanceof TextView
        && (exact
            ? ((TextView) v).getText().toString().equals(text)
            : ((TextView) v).getText().toString().contains(text))) return v;
    if (text.contentEquals(v.getContentDescription() == null ? "" : v.getContentDescription()))
      return v;
    if (v instanceof ViewGroup) {
      ViewGroup g = (ViewGroup) v;
      for (int i = 0; i < g.getChildCount(); i++) {
        View found = find(g.getChildAt(i), text, exact);
        if (found != null) return found;
      }
    }
    return null;
  }

  private static void waitFor(ActivityScenario<MainActivity> activity, String text)
      throws Exception {
    long deadline = System.currentTimeMillis() + 45000;
    boolean[] present = {false};
    while (System.currentTimeMillis() < deadline) {
      activity.onActivity(
          a -> present[0] = find(a.getWindow().getDecorView(), text, false) != null);
      if (present[0]) return;
      Thread.sleep(100);
    }
    fail("Screen text missing: " + text);
  }

  private static void click(ActivityScenario<MainActivity> activity, String text) {
    activity.onActivity(
        a -> {
          View target = find(a.getWindow().getDecorView(), text, true);
          assertNotNull(text, target);
          if (!target.isClickable() && target.getParent() instanceof View)
            target = (View) target.getParent();
          assertTrue(target.performClick());
        });
  }
}
