package io.github.dpsmpx.dplearn;

import static io.github.dpsmpx.dplearn.Engine.object;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.os.*;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Native, offline UI. Every learning result comes from the packaged Python core. */
public final class MainActivity extends Activity {
  private final ExecutorService worker = Executors.newSingleThreadExecutor();
  private Engine engine;
  private JSONObject data = new JSONObject(), task;
  private FrameLayout frame;
  private LinearLayout body, content, navigation;
  private View loading;
  private String screen = "home", space = "pilot", selected = "", filter = "", token = "";
  private boolean busy = false;
  private int minutes = 45, fatigue = 2;
  private JSONObject restoredDrafts;
  private final Map<String, View> fields = new HashMap<>();
  private static final int EXPORT = 10, IMPORT = 11, IMPORT_SOURCE = 12;

  private interface Result {
    void done(JSONObject value) throws Exception;
  }

  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    space = prefs().getString("space", "pilot");
    minutes = prefs().getInt("minutes", 45);
    fatigue = prefs().getInt("fatigue", 2);
    if (state != null) {
      screen = state.getString("screen", "home");
      selected = state.getString("selected", "");
      filter = state.getString("filter", "");
      try {
        restoredDrafts = new JSONObject(state.getString("drafts", "{}"));
      } catch (JSONException ignored) {
      }
    }
    token = prefs().getString("token-" + space, "");
    engine = new Engine(this);
    frame = new FrameLayout(this);
    frame.addView(new Aero.Landscape(this), new FrameLayout.LayoutParams(-1, -1));
    body = new LinearLayout(this);
    body.setOrientation(LinearLayout.VERTICAL);
    frame.addView(body, new FrameLayout.LayoutParams(-1, -1));
    ViewCompat.setOnApplyWindowInsetsListener(
        body,
        (view, insets) -> {
          androidx.core.graphics.Insets bars =
              insets.getInsets(
                  WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.ime());
          view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
          return insets;
        });
    setContentView(frame);
    showLoading(true);
    worker.execute(
        () -> {
          try {
            engine.initialize();
            JSONObject snap = engine.request("snapshot", args());
            runOnUiThread(
                () -> {
                  if (isDestroyed()) return;
                  data = snap;
                  showLoading(false);
                  if (screen.equals("task") && !token.isEmpty()) resumeTask(token);
                  else render();
                });
          } catch (Exception e) {
            runOnUiThread(
                () -> {
                  showLoading(false);
                  error(e);
                  buttonAtRoot("Повторить загрузку", () -> recreate());
                });
          }
        });
  }

  private android.content.SharedPreferences prefs() {
    return getSharedPreferences("ui", MODE_PRIVATE);
  }

  private int dp(float n) {
    return Aero.dp(this, n);
  }

  private JSONObject args() {
    return object("space", space, "minutes", minutes, "fatigue", fatigue);
  }

  private JSONArray array(JSONObject o, String key) {
    JSONArray a = o.optJSONArray(key);
    return a == null ? new JSONArray() : a;
  }

  private String text(JSONObject o, String key) {
    return o.isNull(key) ? "—" : o.optString(key, "—");
  }

  private void api(String op, JSONObject request, Result result) {
    if (busy) return;
    try {
      request.put("space", space);
    } catch (JSONException ignored) {
    }
    showLoading(true);
    worker.execute(
        () -> {
          try {
            JSONObject response = engine.request(op, request);
            runOnUiThread(
                () -> {
                  if (isDestroyed()) return;
                  showLoading(false);
                  try {
                    result.done(response);
                  } catch (Exception e) {
                    error(e);
                  }
                });
          } catch (Exception e) {
            runOnUiThread(
                () -> {
                  if (isDestroyed()) return;
                  showLoading(false);
                  error(e);
                });
          }
        });
  }

  private void showLoading(boolean visible) {
    busy = visible;
    if (loading != null) {
      frame.removeView(loading);
      loading = null;
    }
    if (visible) {
      FrameLayout overlay = new FrameLayout(this);
      overlay.setBackgroundColor(0x55e8faff);
      overlay.setClickable(true);
      ProgressBar progress = new ProgressBar(this);
      FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(dp(48), dp(48), Gravity.CENTER);
      overlay.addView(progress, p);
      loading = overlay;
      frame.addView(overlay, new FrameLayout.LayoutParams(-1, -1));
    }
  }

  private void reload() {
    api(
        "snapshot",
        args(),
        r -> {
          data = r;
          render();
        });
  }

  private void go(String page) {
    screen = page;
    filter = "";
    hideKeyboard();
    render();
  }

  private void hideKeyboard() {
    View v = getCurrentFocus();
    if (v != null)
      ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE))
          .hideSoftInputFromWindow(v.getWindowToken(), 0);
  }

  private void error(Exception e) {
    new AlertDialog.Builder(this)
        .setTitle("Не удалось выполнить действие")
        .setMessage(e.getMessage() == null ? e.toString() : e.getMessage())
        .setPositiveButton("Понятно", null)
        .show();
  }

  private void toast(String s) {
    Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
  }

  private void buttonAtRoot(String title, Runnable run) {
    TextView v = label(title, 18, true);
    v.setPadding(dp(24), dp(30), dp(24), dp(30));
    v.setOnClickListener(w -> run.run());
    body.addView(v);
  }

  private TextView label(String title, int size, boolean bold) {
    TextView v = new TextView(this);
    v.setText(title);
    v.setTextSize(size);
    v.setTextColor(Aero.INK);
    v.setLineSpacing(dp(3), 1);
    if (bold) v.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
    return v;
  }

  private void addText(LinearLayout parent, String s, int size, boolean bold) {
    TextView v = label(s, size, bold);
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
    p.bottomMargin = dp(7);
    parent.addView(v, p);
  }

  private void small(LinearLayout p, String s) {
    TextView v = label(s, 13, false);
    v.setTextColor(Aero.MUTED);
    p.addView(v);
  }

  private LinearLayout card() {
    LinearLayout v = new LinearLayout(this);
    v.setOrientation(LinearLayout.VERTICAL);
    v.setPadding(dp(18), dp(17), dp(18), dp(18));
    v.setBackground(Aero.glass(0xf3ffffff, 0xdaf3fbfc, 22, this));
    v.setElevation(dp(2));
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
    p.bottomMargin = dp(15);
    content.addView(v, p);
    return v;
  }

  private TextView button(LinearLayout parent, String title, boolean primary, Runnable action) {
    TextView b = label(title, 15, true);
    b.setGravity(Gravity.CENTER);
    b.setMinHeight(dp(48));
    b.setPadding(dp(14), dp(12), dp(14), dp(12));
    b.setTextColor(primary ? Color.WHITE : Aero.BLUE);
    b.setBackground(
        primary
            ? Aero.glass(0xff42bdd4, 0xff087f9f, 14, this)
            : Aero.glass(0xcaffffff, 0x99d9eff5, 14, this));
    b.setClickable(true);
    b.setFocusable(true);
    b.setOnClickListener(
        v -> {
          if (!busy) action.run();
        });
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
    p.topMargin = dp(10);
    parent.addView(b, p);
    return b;
  }

  private EditText input(
      LinearLayout p, String key, String caption, String value, boolean multiline, boolean number) {
    small(p, caption);
    EditText e = new EditText(this);
    e.setTextColor(Aero.INK);
    e.setTextSize(16);
    e.setPadding(dp(12), dp(10), dp(12), dp(10));
    e.setBackground(Aero.glass(0xebffffff, 0xc5ffffff, 12, this));
    e.setInputType(
        number
            ? android.text.InputType.TYPE_CLASS_NUMBER
            : android.text.InputType.TYPE_CLASS_TEXT
                | (multiline
                    ? android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
                    : android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES));
    e.setSingleLine(!multiline);
    if (multiline) {
      e.setMinLines(4);
      e.setGravity(Gravity.TOP);
    }
    e.setText(value);
    e.setContentDescription(caption);
    e.setTag(key);
    fields.put(key, e);
    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
    lp.topMargin = dp(5);
    lp.bottomMargin = dp(14);
    p.addView(e, lp);
    return e;
  }

  private Spinner spinner(
      LinearLayout p, String key, String caption, String[] choices, int selection) {
    small(p, caption);
    Spinner s = new Spinner(this);
    s.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, choices));
    s.setSelection(Math.max(0, selection));
    s.setMinimumHeight(dp(48));
    s.setContentDescription(caption);
    s.setTag(key);
    fields.put(key, s);
    p.addView(s, new LinearLayout.LayoutParams(-1, dp(52)));
    return s;
  }

  private int number(EditText input, int min, int max) {
    int n = Integer.parseInt(input.getText().toString().trim());
    if (n < min || n > max)
      throw new IllegalArgumentException("Введите число от " + min + " до " + max);
    return n;
  }

  private void put(JSONObject o, String k, Object v) {
    try {
      o.put(k, v);
    } catch (JSONException e) {
      throw new IllegalArgumentException(e);
    }
  }

  private void guarded(Runnable action) {
    try {
      action.run();
    } catch (Exception e) {
      error(e);
    }
  }

  private void render() {
    body.removeAllViews();
    fields.clear();
    LinearLayout header = new LinearLayout(this);
    header.setGravity(Gravity.CENTER_VERTICAL);
    header.setPadding(dp(22), dp(9), dp(22), dp(9));
    Aero.Orb logo = new Aero.Orb(this, "leaf");
    header.addView(logo, new LinearLayout.LayoutParams(dp(37), dp(37)));
    TextView brand = label("  DPlearn", 23, true);
    header.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
    TextView mode =
        label(
            space.equals("pilot")
                ? "ПИЛОТ · БАЙЕС"
                : space.equals("personal") ? "МОИ ДАННЫЕ" : "ИМПОРТ",
            10,
            true);
    mode.setTextColor(Aero.BLUE);
    mode.setPadding(dp(10), dp(9), dp(10), dp(9));
    mode.setBackground(Aero.glass(0xcfffffff, 0x75ffffff, 20, this));
    mode.setContentDescription("Выбрать пространство данных");
    mode.setOnClickListener(v -> chooseSpace());
    header.addView(mode);
    body.addView(header);
    ScrollView scroll = new ScrollView(this);
    scroll.setFillViewport(true);
    scroll.setClipToPadding(false);
    content = new LinearLayout(this);
    content.setOrientation(LinearLayout.VERTICAL);
    content.setPadding(dp(20), dp(15), dp(20), dp(22));
    scroll.addView(content);
    body.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
    switch (screen) {
      case "map":
        map();
        break;
      case "detail":
        detail();
        break;
      case "practice":
        practice();
        break;
      case "task":
        task();
        break;
      case "journal":
        journal();
        break;
      case "more":
        more();
        break;
      case "errors":
        errors();
        break;
      case "goals":
        goals();
        break;
      case "files":
        files();
        break;
      case "library":
        library();
        break;
      default:
        home();
    }
    navigation = new LinearLayout(this);
    navigation.setPadding(dp(8), dp(5), dp(8), dp(7));
    navigation.setBackground(Aero.glass(0xfaffffff, 0xe5e9f6f3, 20, this));
    nav("home", "home", "Сегодня");
    nav("map", "map", "Карта");
    nav("practice", "play", "Практика");
    nav("journal", "journal", "Журнал");
    nav("more", "more", "Ещё");
    body.addView(navigation);
    if (restoredDrafts != null && (!screen.equals("task") || task != null)) {
      for (String key : fields.keySet()) {
        View v = fields.get(key);
        if (restoredDrafts.has(key)) {
          if (v instanceof EditText) ((EditText) v).setText(restoredDrafts.optString(key));
          else if (v instanceof Spinner) ((Spinner) v).setSelection(restoredDrafts.optInt(key));
        }
      }
      restoredDrafts = null;
    }
  }

  private void nav(String page, String icon, String title) {
    LinearLayout b = new LinearLayout(this);
    b.setOrientation(LinearLayout.VERTICAL);
    b.setGravity(Gravity.CENTER);
    b.setPadding(0, dp(4), 0, dp(4));
    Aero.Orb orb = new Aero.Orb(this, icon);
    b.addView(orb, new LinearLayout.LayoutParams(dp(30), dp(30)));
    TextView t = label(title, 10, screen.equals(page));
    t.setTextColor(screen.equals(page) ? Aero.BLUE : Aero.MUTED);
    b.addView(t);
    if (screen.equals(page)) b.setBackground(Aero.glass(0xa6c6eff6, 0x57ffffff, 15, this));
    b.setContentDescription(title);
    b.setFocusable(true);
    b.setOnClickListener(
        v -> {
          if (!busy) go(page);
        });
    navigation.addView(b, new LinearLayout.LayoutParams(0, -2, 1));
  }

  private void heading(String eyebrow, String title, String subtitle) {
    TextView e = label(eyebrow, 11, true);
    e.setLetterSpacing(.16f);
    e.setTextColor(Aero.BLUE);
    content.addView(e);
    addText(content, title, 30, true);
    if (!subtitle.isEmpty()) {
      TextView sub = label(subtitle, 14, false);
      sub.setTextColor(Aero.MUTED);
      LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
      lp.bottomMargin = dp(20);
      content.addView(sub, lp);
    }
  }

  private JSONObject comp(String id) {
    JSONArray list = array(data, "competencies");
    for (int i = 0; i < list.length(); i++)
      if (list.optJSONObject(i).optString("id").equals(id)) return list.optJSONObject(i);
    return new JSONObject();
  }

  private void openComp(String id) {
    selected = id;
    go("detail");
  }

  private void home() {
    heading(
        "РАСТИ В СВОЁМ РИТМЕ",
        "Новый день.\nНовый навык.",
        "Маленькие шаги. Проверяемый прогресс.");
    LinearLayout hero = card();
    Aero.Orb orb = new Aero.Orb(this, "leaf");
    hero.addView(orb, new LinearLayout.LayoutParams(dp(62), dp(62)));
    addText(hero, "Знания, которые\nостаются с тобой", 23, true);
    small(hero, "От первой попытки до самостоятельного решения. Твой следующий шаг уже здесь.");
    button(
        hero,
        "Начать сессию  →",
        true,
        () -> {
          if (array(data, "actions").length() > 0)
            startAction(array(data, "actions").optJSONObject(0));
          else go("practice");
        });
    JSONObject stats = data.optJSONObject("stats");
    if (stats == null) stats = new JSONObject();
    LinearLayout row = new LinearLayout(this);
    row.setGravity(Gravity.CENTER);
    String[] values = {
      stats.optInt("mastered") + "", stats.optInt("reviews") + "", stats.optInt("verified") + ""
    };
    String[] titles = {"освоено", "повторить", "подтверждений"};
    for (int i = 0; i < 3; i++) {
      LinearLayout col = new LinearLayout(this);
      col.setOrientation(LinearLayout.VERTICAL);
      col.setGravity(Gravity.CENTER);
      TextView n = label(values[i], 27, true);
      n.setTextColor(i == 0 ? Aero.GREEN : Aero.BLUE);
      col.addView(n);
      col.addView(label(titles[i], 11, false));
      row.addView(col, new LinearLayout.LayoutParams(0, dp(78), 1));
    }
    content.addView(row);
    LinearLayout budget = card();
    addText(budget, "План на сегодня", 21, true);
    small(
        budget, text(data, "today") + "  ·  " + minutes + " минут  ·  усталость " + fatigue + "/5");
    button(budget, "Изменить время и нагрузку", false, () -> sessionSettings());
    JSONArray notes = array(data, "notes");
    for (int i = 0; i < notes.length(); i++) addText(content, notes.optString(i), 14, false);
    JSONArray actions = array(data, "actions");
    if (actions.length() == 0) {
      LinearLayout empty = card();
      addText(empty, "Есть место для начала", 20, true);
      small(
          empty,
          array(data, "competencies").length() == 0
              ? "Заполни цель и карту компетенций в редакторе данных. Или открой пилот по"
                  + " вероятности в верхнем меню."
              : "Подходящих действий сейчас нет. Проверь цели или измени бюджет сессии.");
      button(empty, "Цели и данные", false, () -> go("goals"));
    }
    for (int i = 0; i < actions.length(); i++) {
      JSONObject a = actions.optJSONObject(i);
      LinearLayout c = card();
      small(c, String.format(Locale.ROOT, "ШАГ %02d   ·   %d МИН", i + 1, a.optInt("minutes")));
      addText(c, a.optString("title"), 18, true);
      small(c, a.optString("why"));
      button(c, "Открыть шаг  →", true, () -> startAction(a));
      button(
          c,
          "Почему этот шаг?",
          false,
          () ->
              showText(
                  a.optString("title"),
                  "Почему сейчас: "
                      + a.optString("why")
                      + "\n\nКак проверим: "
                      + a.optString("verify")
                      + "\n\nПри успехе: "
                      + a.optString("if_success")
                      + "\n\nПри провале: "
                      + a.optString("if_fail")
                      + "\n\nПоддержка: "
                      + a.optString("support")
                      + " · режим "
                      + a.optString("mode")));
    }
    LinearLayout trust = card();
    addText(trust, "Твой прогресс заслуживает доверия", 16, true);
    small(
        trust,
        "Статусы рассчитываются из доказательств. Самооценка, подсказки и повторно увиденные"
            + " решения учитываются отдельно.");
    button(trust, "Открыть панель решений", false, () -> report("dashboard", false));
  }

  private void sessionSettings() {
    LinearLayout p = dialogColumn();
    EditText m = input(p, "budget", "Минут на сессию", minutes + "", false, true);
    Spinner f =
        spinner(
            p,
            "fatigue",
            "Усталость",
            new String[] {
              "1 · много сил", "2 · обычная", "3 · заметная", "4 · высокая", "5 · нужен отдых"
            },
            fatigue - 1);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Твой ритм")
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Обновить", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        guarded(
                            () -> {
                              minutes = number(m, 5, 600);
                              fatigue = f.getSelectedItemPosition() + 1;
                              prefs()
                                  .edit()
                                  .putInt("minutes", minutes)
                                  .putInt("fatigue", fatigue)
                                  .apply();
                              d.dismiss();
                              reload();
                            })));
    d.show();
  }

  private void map() {
    heading(
        "КАРТА КОМПЕТЕНЦИЙ",
        "Всё связано",
        "Знания создают основу. Практика превращает их в умение.");
    LinearLayout search = card();
    EditText query = input(search, "search", "Найти по названию или id", filter, false, false);
    button(
        search,
        "Найти",
        false,
        () -> {
          filter = query.getText().toString().trim().toLowerCase(Locale.ROOT);
          render();
        });
    JSONArray comps = array(data, "competencies");
    int shown = 0;
    for (int i = 0; i < comps.length(); i++) {
      JSONObject c = comps.optJSONObject(i);
      if (!(c.optString("title") + c.optString("id") + c.optString("status_ru"))
          .toLowerCase(Locale.ROOT)
          .contains(filter)) continue;
      shown++;
      LinearLayout card = card();
      JSONObject spec = c.optJSONObject("spec");
      small(
          card,
          spec.optString("layer").equals("skill") ? "ПРАКТИЧЕСКОЕ УМЕНИЕ" : "ОСНОВА · ЗНАНИЕ");
      addText(card, c.optString("title"), 19, true);
      TextView state =
          label(
              c.optString("status_ru")
                  + "   ·   "
                  + level(c, "level")
                  + " / L"
                  + spec.optInt("required_level"),
              13,
              true);
      state.setTextColor(c.optString("status").equals("mastered") ? Aero.GREEN : Aero.BLUE);
      card.addView(state);
      small(card, c.optString("reason"));
      JSONArray req = array(spec, "requires");
      if (req.length() > 0) {
        small(card, "ОПИРАЕТСЯ НА");
        for (int k = 0; k < req.length(); k++) {
          String id = req.optString(k);
          TextView link = label("↳ " + comp(id).optString("title", id), 13, false);
          link.setTextColor(Aero.BLUE);
          link.setMinHeight(dp(40));
          link.setGravity(Gravity.CENTER_VERTICAL);
          link.setOnClickListener(v -> openComp(id));
          card.addView(link);
        }
      }
      button(card, "Доказательства и ворота  →", false, () -> openComp(c.optString("id")));
    }
    if (shown == 0) {
      LinearLayout c = card();
      addText(c, "Пока ничего не найдено", 19, true);
      small(c, "Измени поиск или добавь карту домена в редакторе данных.");
      button(c, "Редактор данных", false, () -> go("files"));
    }
  }

  private String level(JSONObject c, String key) {
    return c.isNull(key) ? "L?" : "L" + c.optInt(key);
  }

  private void detail() {
    JSONObject c = comp(selected);
    if (c.length() == 0) {
      go("map");
      return;
    }
    JSONObject spec = c.optJSONObject("spec");
    heading(c.optString("id"), c.optString("title"), c.optString("reason"));
    LinearLayout summary = card();
    addText(summary, c.optString("status_ru"), 23, true);
    small(
        summary,
        "Уровень "
            + level(c, "level")
            + " · независимо "
            + level(c, "verified_level")
            + " · требуется L"
            + spec.optInt("required_level"));
    small(summary, "Следующая проверка: " + text(c, "due"));
    button(
        summary,
        "Практиковать эту компетенцию",
        true,
        () -> {
          screen = "practice";
          filter = selected;
          render();
        });
    JSONArray gates = array(c, "gates");
    for (int i = 0; i < gates.length(); i++) {
      JSONObject gate = gates.optJSONObject(i);
      LinearLayout g = card();
      addText(
          g,
          (gate.optBoolean("verified") ? "✓ " : gate.optBoolean("satisfied") ? "◐ " : "○ ")
              + gate.optString("title"),
          16,
          true);
      small(
          g,
          "Доказательств: "
              + gate.optInt("count")
              + " · требуется: "
              + gate.optInt("need")
              + (gate.optBoolean("unstable") ? " · нестабильно" : ""));
      if (!gate.isNull("next_delay"))
        small(g, "Нужна задержка: " + gate.optInt("next_delay") + " дн.");
    }
    button(
        content,
        "Полное объяснение ядра",
        false,
        () -> showText("Почему такой статус", c.optString("explain")));
    button(content, "Записать ошибку", false, () -> errorForm(selected));
    button(content, "К карте", false, () -> go("map"));
  }

  private void practice() {
    heading(
        "ПОПЫТКА ПЕРЕД ОБЪЯСНЕНИЕМ",
        "Попробуй сам",
        "Сначала зафиксируй уверенность. Затем реши задачу и сравни результат.");
    JSONArray pending = array(data, "pending");
    for (int i = 0; i < pending.length(); i++) {
      JSONObject p = pending.optJSONObject(i);
      LinearLayout c = card();
      addText(c, "Продолжить попытку", 18, true);
      small(
          c,
          p.optString("item")
              + (p.optBoolean("answered") ? " · ожидает оценки" : " · ответ ещё не отправлен"));
      button(c, "Продолжить  →", true, () -> resumeTask(p.optString("token")));
    }
    if (!filter.isEmpty()) {
      LinearLayout f = card();
      small(f, "Компетенция: " + comp(filter).optString("title", filter));
      button(
          f,
          "Показать весь банк",
          false,
          () -> {
            filter = "";
            render();
          });
    }
    JSONArray bank = array(data, "bank");
    int count = 0;
    for (int i = 0; i < bank.length(); i++) {
      JSONObject item = bank.optJSONObject(i);
      if (!filter.isEmpty() && !item.optString("competency").equals(filter)) continue;
      count++;
      LinearLayout c = card();
      small(c, comp(item.optString("competency")).optString("title", item.optString("competency")));
      addText(c, item.optString("gate_title"), 18, true);
      small(
          c,
          item.optString("id")
              + "\n"
              + (item.optString("kind").equals("template")
                  ? "Новый числовой вариант"
                  : item.optString("fresh").equals("new")
                      ? "Задача ещё не решалась"
                      : "Уже встречалась · качество будет снижено"));
      button(c, "Открыть задачу  →", false, () -> startForm(item, "assessment", "S3"));
    }
    if (count == 0) {
      LinearLayout c = card();
      addText(c, "Банк задач пока пуст", 19, true);
      small(
          c,
          "Добавь items.toml в своём домене или выбери пилот «Байес». Свободные попытки также можно"
              + " записывать блоком свидетельств.");
      button(c, "Добавить свидетельства", false, () -> logForm());
      button(c, "Редактор банка", false, () -> go("files"));
    }
  }

  private void startAction(JSONObject action) {
    String cid = action.optString("competency");
    JSONArray bank = array(data, "bank");
    JSONObject best = null;
    JSONObject c = comp(cid);
    JSONArray gates = array(c, "gates");
    String needed = "";
    for (int i = 0; i < gates.length(); i++)
      if (!gates.optJSONObject(i).optBoolean("verified")) {
        needed = gates.optJSONObject(i).optString("gate");
        break;
      }
    if (action.optString("kind").equals("review")) needed = "recall";
    for (int i = 0; i < bank.length(); i++) {
      JSONObject it = bank.optJSONObject(i);
      if (!it.optString("competency").equals(cid)) continue;
      if (!it.optString("gate").equals(needed)) continue;
      if (best == null
          || it.optString("kind").equals("template")
          || it.optString("fresh").equals("new")) best = it;
      if (it.optString("fresh").equals("new")) break;
    }
    if (best != null)
      startForm(best, action.optString("mode", "assessment"), action.optString("support", "S3"));
    else {
      showText(
          "Следующий шаг",
          action.optString("title")
              + "\n\n"
              + action.optString("why")
              + "\n\nПроверка: "
              + action.optString("verify")
              + "\n\n"
              + "Для этого шага в банке нет подходящей задачи. Используй протокол и роли из"
              + " библиотеки, затем добавь блок свидетельств в журнал.");
      screen = "practice";
      filter = cid;
      render();
    }
  }

  private void startForm(JSONObject item, String mode, String support) {
    LinearLayout p = dialogColumn();
    addText(p, "Оцени вероятность правильного ответа до начала решения.", 15, false);
    EditText confidence = input(p, "confidence", "Уверенность, 0–100%", "50", false, true);
    String[] supports = {
      "S0 · полное ведение",
      "S1 · частичное ведение",
      "S2 · минимальная подсказка",
      "S3 · без подсказок",
      "S4 · самостоятельно"
    };
    Spinner s =
        spinner(
            p,
            "support",
            "Поддержка",
            supports,
            Math.max(0, Math.min(4, support.length() > 1 ? support.charAt(1) - '0' : 3)));
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Перед попыткой")
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Начать", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        guarded(
                            () -> {
                              int conf = number(confidence, 0, 100);
                              d.dismiss();
                              api(
                                  "start",
                                  object(
                                      "item",
                                      item.optString("id"),
                                      "confidence",
                                      conf,
                                      "support",
                                      "S" + s.getSelectedItemPosition(),
                                      "mode",
                                      mode),
                                  r -> {
                                    task = r;
                                    token = r.optString("token");
                                    prefs().edit().putString("token-" + space, token).apply();
                                    go("task");
                                  });
                            })));
    d.show();
  }

  private void resumeTask(String id) {
    token = id;
    prefs().edit().putString("token-" + space, token).apply();
    api(
        "resume",
        object("token", id),
        r -> {
          task = r;
          if (r.optJSONObject("result") != null) {
            showResult(r.optJSONObject("result"));
            return;
          }
          screen = "task";
          render();
          if (r.optBoolean("answered")) answer("resume");
        });
  }

  private void task() {
    if (task == null) {
      if (!token.isEmpty()) {
        body.post(() -> resumeTask(token));
        return;
      }
      go("practice");
      return;
    }
    heading("ТИХОЕ ВРЕМЯ ДЛЯ ПРАКТИКИ", "Твоя попытка", task.optString("item"));
    LinearLayout c = card();
    small(c, "Уверенность: " + task.optInt("confidence") + "% · " + task.optString("support"));
    addText(c, task.optString("text"), 20, true);
    if (task.optBoolean("answered")) {
      small(c, "Ответ уже сохранён. Осталось оценить его по рубрике.");
      button(c, "Продолжить оценку", true, () -> answer("resume"));
    } else {
      EditText response =
          input(
              c,
              "answer-" + token,
              "Твой ответ",
              prefs().getString("draft-" + token, ""),
              true,
              false);
      final String draftKey = "draft-" + token;
      response.addTextChangedListener(
          new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            public void onTextChanged(CharSequence s, int start, int before, int count) {
              prefs().edit().putString(draftKey, s.toString()).apply();
            }

            public void afterTextChanged(android.text.Editable e) {}
          });
      if (task.optString("format").equals("numeric") || task.optString("format").equals("choice")) {
        JSONArray errors = array(data, "errors");
        boolean hasErrors = false;
        for (int i = 0; i < errors.length(); i++) {
          JSONObject error = errors.optJSONObject(i);
          if (error.optString("competency").equals(task.optString("competency"))
              && !error.optString("status").equals("closed")
              && !error.optString("status").equals("wontfix")) hasErrors = true;
        }
        if (hasErrors)
          input(
              c, "closes-auto", "Проверяет исправление ошибок: id через запятую", "", false, false);
      }
      button(c, "Отправить ответ  →", true, () -> answer(response.getText().toString()));
    }
    small(
        content,
        "Черновик попытки сохранён на устройстве. Уверенность и поддержка зафиксированы до"
            + " решения.");
    button(
        content,
        "Вернуться к практике",
        false,
        () -> {
          screen = "practice";
          reload();
        });
  }

  private void answer(String value) {
    JSONArray closes = new JSONArray();
    View closeField = fields.get("closes-auto");
    if (closeField instanceof EditText) {
      for (String id : ((EditText) closeField).getText().toString().split(","))
        if (!id.trim().isEmpty()) closes.put(id.trim());
    }
    api(
        "answer",
        object("token", token, "answer", value, "closes", closes),
        r -> {
          if (r.optBoolean("needs_assessment")) {
            try {
              task.put("answered", true);
            } catch (JSONException ignored) {
            }
            render();
            assessment(r);
          } else showResult(r);
        });
  }

  private void assessment(JSONObject result) {
    LinearLayout p = dialogColumn();
    addText(p, "Твой ответ", 17, true);
    small(p, result.optString("answer"));
    addText(p, "Рубрика", 17, true);
    small(p, result.optString("rubric"));
    EditText perf = input(p, "performance", "Оценка по рубрике, 0–100", "0", false, true);
    String[] graderIds = {"self", "ai_same", "ai_fresh", "ai_other", "human", "external"};
    Spinner grader =
        spinner(
            p,
            "grader",
            "Кто проверил",
            new String[] {
              "Самооценка",
              "ИИ в учебном контексте",
              "ИИ в чистом контексте",
              "Другая модель в чистом контексте",
              "Человек по рубрике",
              "Внешний результат"
            },
            0);
    EditText model = input(p, "model", "Модель / проверяющий (необязательно)", "", false, false);
    EditText closes =
        input(p, "closes", "Закрывает ошибки: id через запятую (необязательно)", "", false, false);
    small(
        p,
        "Самооценка не подтверждает освоение. Для независимой оценки отправь пакет Examiner в"
            + " отдельный чистый контекст.");
    button(
        p,
        "Копировать пакет Examiner",
        false,
        () -> api("packet", object("token", token), r -> copy(r.optString("text"))));
    ScrollView sc = new ScrollView(this);
    sc.addView(p);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Проверка свободного ответа")
            .setView(sc)
            .setNegativeButton("Позже", null)
            .setPositiveButton("Записать оценку", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        guarded(
                            () -> {
                              int score = number(perf, 0, 100);
                              JSONArray ids = new JSONArray();
                              for (String id : closes.getText().toString().split(","))
                                if (!id.trim().isEmpty()) ids.put(id.trim());
                              d.dismiss();
                              api(
                                  "assess",
                                  object(
                                      "token",
                                      token,
                                      "performance",
                                      score,
                                      "grader",
                                      graderIds[grader.getSelectedItemPosition()],
                                      "model",
                                      model.getText().toString().trim(),
                                      "closes",
                                      ids),
                                  this::showResult);
                            })));
    d.show();
  }

  private void showResult(JSONObject result) {
    String key = result.isNull("key") ? "" : ("\n\nПравильный ответ: " + result.opt("key"));
    String status = result.optBoolean("success") ? "Успешная попытка" : "Есть над чем поработать";
    showText(
        status,
        result.optString("message")
            + "\nКачество доказательства: "
            + result.optInt("quality")
            + "\n"
            + key
            + "\n\n"
            + result.optString("rubric")
            + "\n\nСтатус компетенции пересчитан ядром из всех свидетельств.");
    prefs().edit().remove("draft-" + token).apply();
    token = "";
    prefs().edit().remove("token-" + space).apply();
    task = null;
    screen = "practice";
    reload();
  }

  private void journal() {
    heading(
        "ИСТОРИЯ, КОТОРОЙ МОЖНО ДОВЕРЯТЬ",
        "Твои свидетельства",
        "Попытки, ошибки и выводы. Каждая запись остаётся частью пути.");
    button(content, "+ Добавить свидетельства", true, () -> logForm());
    button(content, "Завершить учебную сессию", false, () -> sessionForm());
    button(content, "Открытые ошибки", false, () -> go("errors"));
    JSONArray evs = array(data, "events");
    if (evs.length() == 0) {
      LinearLayout c = card();
      addText(c, "История начинается с попытки", 20, true);
      small(c, "Реши первую задачу или добавь свидетельства из учебной сессии.");
    }
    for (int i = evs.length() - 1; i >= 0; i--) {
      JSONObject e = evs.optJSONObject(i);
      LinearLayout c = card();
      small(c, e.optString("date") + " · " + e.optString("id", e.optString("type")));
      String type = e.optString("type");
      String title =
          type.equals("attempt")
              ? "Попытка · " + e.optInt("performance") + "%"
              : type.equals("error")
                  ? "Разбор ошибки"
                  : type.equals("session") ? "Сессия · " + e.optInt("minutes") + " мин" : type;
      addText(c, title, 18, true);
      if (e.has("competency"))
        small(c, comp(e.optString("competency")).optString("title", e.optString("competency")));
      small(
          c,
          e.optString("item", e.optString("what", e.optString("text", e.optString("note", "")))));
      button(c, "Посмотреть запись", false, () -> showText("Событие журнала", pretty(e)));
    }
  }

  private String pretty(JSONObject o) {
    try {
      return o.toString(2);
    } catch (JSONException e) {
      return o.toString();
    }
  }

  private void logForm() {
    LinearLayout p = dialogColumn();
    small(
        p,
        "Вставь JSON, JSONL или JSON-блок свидетельств от ИИ. Ядро проверит схему и ссылки до"
            + " записи. grader=auto присваивается встроенным проверяющим.");
    EditText raw =
        input(p, "evidence", "Блок свидетельств", "{\"type\":\"note\",\"text\":\"\"}", true, false);
    raw.setMinLines(8);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Добавить в журнал")
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Проверить и записать", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w -> {
                      api(
                          "log",
                          object("text", raw.getText().toString()),
                          r -> {
                            d.dismiss();
                            toast(r.optString("message"));
                            reload();
                          });
                    }));
    d.show();
  }

  private void sessionForm() {
    LinearLayout p = dialogColumn();
    EditText m = input(p, "sessionMinutes", "Длительность, минут", minutes + "", false, true);
    EditText admin = input(p, "adminMinutes", "Из них администрирование, минут", "0", false, true);
    EditText note = input(p, "sessionNote", "Вывод сессии", "", true, false);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Завершить сессию")
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Сохранить", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        guarded(
                            () -> {
                              int mins = number(m, 1, 1440), adm = number(admin, 0, 1440);
                              if (adm > mins)
                                throw new IllegalArgumentException(
                                    "Администрирование не может быть дольше сессии");
                              JSONObject ev =
                                  object(
                                      "type",
                                      "session",
                                      "session",
                                      "mobile-" + UUID.randomUUID(),
                                      "minutes",
                                      mins,
                                      "admin_min",
                                      adm,
                                      "fatigue_start",
                                      fatigue,
                                      "fatigue_end",
                                      fatigue,
                                      "note",
                                      note.getText().toString());
                              api(
                                  "log",
                                  object("text", ev.toString()),
                                  r -> {
                                    d.dismiss();
                                    toast("Сессия сохранена");
                                    reload();
                                  });
                            })));
    d.show();
  }

  private void errors() {
    heading(
        "ОШИБКА — ЭТО ДАННЫЕ",
        "Найти причину",
        "Разобраться, изменить подход и проверить на новой задаче.");
    JSONArray list = array(data, "errors");
    int open = 0;
    for (int i = 0; i < list.length(); i++) {
      JSONObject e = list.optJSONObject(i);
      if (e.optString("status").equals("closed") || e.optString("status").equals("wontfix"))
        continue;
      open++;
      LinearLayout c = card();
      small(c, e.optString("id") + " · " + e.optString("class"));
      addText(c, e.optString("what"), 18, true);
      small(c, "Корень: " + text(e, "root") + "\nИнтервенция: " + text(e, "intervention"));
      if (e.optBoolean("recurring")) small(c, "Рецидив · требуется новый разбор");
      button(c, "Уточнить причину и интервенцию", false, () -> updateError(e));
      button(
          c,
          "Свежая проверка",
          true,
          () -> {
            screen = "practice";
            filter = e.optString("competency");
            render();
          });
    }
    if (open == 0) {
      LinearLayout c = card();
      addText(c, "Открытых ошибок нет", 21, true);
      small(c, "Новые наблюдения появятся здесь после записи разбора.");
    }
    button(content, "+ Записать ошибку", false, () -> errorForm(selected));
  }

  private void errorForm(String cid) {
    JSONArray cs = array(data, "competencies");
    if (cs.length() == 0) {
      toast("Сначала добавь карту компетенций");
      return;
    }
    LinearLayout p = dialogColumn();
    String[] names = new String[cs.length()];
    int pos = 0;
    for (int i = 0; i < cs.length(); i++) {
      names[i] = cs.optJSONObject(i).optString("title");
      if (cs.optJSONObject(i).optString("id").equals(cid)) pos = i;
    }
    Spinner c = spinner(p, "errorComp", "Компетенция", names, pos);
    JSONObject classes = data.optJSONObject("error_classes");
    String[] actual = new String[classes.length()], classTitles = new String[classes.length()];
    int idx = 0;
    Iterator<String> keys = classes.keys();
    while (keys.hasNext()) {
      String k = keys.next();
      actual[idx] = k;
      classTitles[idx] = classes.optString(k);
      idx++;
    }
    Spinner cls = spinner(p, "errorClass", "Класс ошибки", classTitles, 0);
    EditText what = input(p, "what", "Что пошло не так", "", true, false);
    EditText root = input(p, "root", "Корневая компетенция (id, необязательно)", "", false, false);
    EditText intervention = input(p, "intervention", "Как изменить подход", "", true, false);
    ScrollView sc = new ScrollView(this);
    sc.addView(p);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Разобрать ошибку")
            .setView(sc)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Сохранить", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        guarded(
                            () -> {
                              if (what.getText().toString().trim().isEmpty())
                                throw new IllegalArgumentException("Опиши ошибку");
                              JSONObject ev =
                                  object(
                                      "type",
                                      "error",
                                      "competency",
                                      cs.optJSONObject(c.getSelectedItemPosition()).optString("id"),
                                      "class",
                                      actual[cls.getSelectedItemPosition()],
                                      "what",
                                      what.getText().toString());
                              if (!root.getText().toString().trim().isEmpty())
                                put(ev, "root", root.getText().toString().trim());
                              if (!intervention.getText().toString().trim().isEmpty())
                                put(ev, "intervention", intervention.getText().toString());
                              api(
                                  "log",
                                  object("text", ev.toString()),
                                  r -> {
                                    d.dismiss();
                                    go("errors");
                                    reload();
                                  });
                            })));
    d.show();
  }

  private void updateError(JSONObject e) {
    LinearLayout p = dialogColumn();
    EditText root =
        input(p, "root", "Корневая компетенция (id)", e.optString("root", ""), false, false);
    EditText action =
        input(p, "intervention", "Интервенция", e.optString("intervention", ""), true, false);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle(e.optString("id"))
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Дополнить разбор", null)
            .create();
    d.setOnShowListener(
        v ->
            d.getButton(-1)
                .setOnClickListener(
                    w -> {
                      JSONObject ev =
                          object(
                              "type",
                              "error_update",
                              "error",
                              e.optString("id"),
                              "root",
                              root.getText().toString().trim(),
                              "intervention",
                              action.getText().toString());
                      api(
                          "log",
                          object("text", ev.toString()),
                          r -> {
                            d.dismiss();
                            reload();
                          });
                    }));
    d.show();
  }

  private void goals() {
    heading(
        "НАПРАВЛЕНИЕ РОСТА",
        "Твои цели",
        "Что ты хочешь уметь — и какое внешнее доказательство это подтвердит.");
    JSONArray list = array(data, "goals");
    if (list.length() == 0) {
      LinearLayout c = card();
      addText(c, "Сформулируй первую цель", 21, true);
      small(
          c,
          "Открой goals.toml в редакторе. Укажи способность, внешний критерий и связанные"
              + " компетенции.");
    }
    for (int i = 0; i < list.length(); i++) {
      JSONObject g = list.optJSONObject(i);
      LinearLayout c = card();
      small(c, g.optString("id") + " · " + g.optString("horizon", "без срока"));
      addText(c, g.optString("statement"), 20, true);
      small(c, "Критерий: " + g.optString("evidence"));
      JSONArray ids = array(g, "competencies");
      for (int j = 0; j < ids.length(); j++) {
        String id = ids.optString(j);
        button(c, comp(id).optString("title", id), false, () -> openComp(id));
      }
    }
    JSONArray projects = array(data, "projects");
    for (int i = 0; i < projects.length(); i++) {
      JSONObject project = projects.optJSONObject(i);
      LinearLayout c = card();
      small(c, "ПРОЕКТ · " + project.optString("status"));
      addText(c, project.optString("title"), 19, true);
      button(c, "План и рубежи проекта", false, () -> showText("Проект", pretty(project)));
    }
    for (String key : new String[] {"backlog", "claims", "experiments"}) {
      JSONArray entries = array(data, key);
      if (entries.length() > 0)
        button(
            content,
            key.equals("backlog")
                ? "Бэклог"
                : key.equals("claims") ? "Проверка источников" : "Эксперименты",
            false,
            () -> showText("Данные", entries.toString()));
    }
    button(content, "Редактировать цели и карту", true, () -> go("files"));
  }

  private void more() {
    heading(
        "ТВОЯ СИСТЕМА ОБУЧЕНИЯ",
        "Больше возможностей",
        "Всё работает на устройстве. Твои данные принадлежат тебе.");
    LinearLayout c = card();
    addText(c, "Осмысленный маршрут", 19, true);
    button(c, "Цели и проекты", false, () -> go("goals"));
    button(c, "Ошибки и первопричины", false, () -> go("errors"));
    button(c, "Недельный обзор", false, () -> weekly());
    button(
        c,
        "Долг обучения и калибровка",
        false,
        () ->
            showText(
                "Что требует внимания",
                array(data, "debt").toString()
                    + "\n\nКалибровка:\n"
                    + pretty(
                        data.optJSONObject("calibration") == null
                            ? new JSONObject()
                            : data.optJSONObject("calibration"))));
    LinearLayout library = card();
    addText(library, "Знание об обучении", 19, true);
    button(library, "Протоколы, методика и роли ИИ", false, () -> go("library"));
    button(library, "Материалы из DPKS · просмотр", false, () -> showDpksSources());
    button(library, "Проверить данные", false, () -> report("validate", false));
    button(library, "Сценарий ядра: путь к освоению", false, () -> report("simulate", false));
    button(
        library,
        "Здоровье системы",
        false,
        () -> showText("Здоровье системы", data.optString("health")));
    LinearLayout storage = card();
    addText(storage, "Данные и настройки", 19, true);
    button(storage, "Редактор определений TOML", false, () -> go("files"));
    button(
        storage,
        "Экспортировать данные в ZIP",
        false,
        () -> {
          Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
          intent.addCategory(Intent.CATEGORY_OPENABLE);
          intent.setType("application/zip");
          intent.putExtra(
              Intent.EXTRA_TITLE, "dplearn-" + space + "-" + data.optString("today") + ".zip");
          startActivityForResult(intent, EXPORT);
        });
    button(
        storage,
        "Импортировать ZIP",
        false,
        () -> {
          Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
          i.addCategory(Intent.CATEGORY_OPENABLE);
          i.setType("*/*");
          startActivityForResult(i, IMPORT);
        });
    button(storage, "Импортировать материал DPKS (JSON)", false, () -> {
      Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
      i.addCategory(Intent.CATEGORY_OPENABLE);
      i.setType("application/json");
      startActivityForResult(i, IMPORT_SOURCE);
    });
    button(storage, "Сменить пространство данных", false, () -> chooseSpace());
    button(storage, "Время и нагрузка", false, () -> sessionSettings());
    small(
        content,
        "DPlearn Android 1.0 · ядро "
            + data.optString("version")
            + "\nFrutiger Aero · офлайн · исходный код dpsmpx/DPlearn");
  }

  private void weekly() {
    LinearLayout p = dialogColumn();
    EditText week =
        input(p, "week", "Неделя в формате ГГГГ-Wнн (пусто — текущая)", "", false, false);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle("Недельный обзор")
            .setView(p)
            .setNegativeButton("Отмена", null)
            .setNeutralButton("Посмотреть", null)
            .setPositiveButton("Сохранить обзор", null)
            .create();
    d.setOnShowListener(
        v -> {
          for (int which : new int[] {-3, -1})
            d.getButton(which)
                .setOnClickListener(
                    w -> {
                      JSONObject req = args();
                      try {
                        req.put("kind", "weekly");
                        req.put("save", which == -1);
                        String value = week.getText().toString().trim();
                        if (!value.isEmpty()) req.put("week", value);
                      } catch (JSONException ignored) {
                      }
                      api(
                          "report",
                          req,
                          r -> {
                            d.dismiss();
                            showText("Недельный обзор", r.optString("text"));
                          });
                    });
        });
    d.show();
  }

  private void report(String kind, boolean save) {
    JSONObject req = args();
    try {
      req.put("kind", kind);
      req.put("save", save);
    } catch (JSONException ignored) {
    }
    api("report", req, r -> showText("Отчёт DPlearn", r.optString("text")));
  }

  private void files() {
    heading(
        "РЕЖИМ АВТОРА",
        "Редактор данных",
        "Определения проверяются перед сохранением. Журнал доступен только для чтения.");
    LinearLayout notice = card();
    small(
        notice,
        "В банке items.toml есть ключи и рубрики. Открывай его для подготовки материала, вне"
            + " учебной попытки.");
    button(notice, "+ Создать определение", false, () -> newDefinition());
    apiLater(
        "files",
        new JSONObject(),
        r -> {
          JSONArray list = array(r, "files");
          for (int i = 0; i < list.length(); i++) {
            String path = list.optString(i);
            if (path.endsWith(".toml") || path.endsWith(".md") || path.endsWith(".jsonl"))
              button(content, path, false, () -> openFile(path));
          }
        });
  }

  private void apiLater(String operation, JSONObject req, Result result) {
    String page = screen;
    body.post(
        () -> {
          if (screen.equals(page))
            api(
                operation,
                req,
                r -> {
                  if (screen.equals(page)) result.done(r);
                });
        });
  }

  private void newDefinition() {
    LinearLayout p = dialogColumn();
    small(
        p,
        "Пути: domains/<домен>/map.toml, domains/<домен>/items.toml, projects/<id>.toml,"
            + " experiments/<id>.toml, profile.toml, goals.toml, backlog.toml или"
            + " sources/claims.toml.");
    EditText path =
        input(p, "newPath", "Относительный путь", "domains/mydomain/map.toml", false, false);
    new AlertDialog.Builder(this)
        .setTitle("Новое определение")
        .setView(p)
        .setNegativeButton("Отмена", null)
        .setPositiveButton(
            "Открыть редактор", (d, w) -> editFile(path.getText().toString().trim(), "", true))
        .show();
  }

  private void openFile(String path) {
    Runnable open =
        () ->
            api(
                "read",
                object("path", path, "authoring", true),
                r -> editFile(path, r.optString("text"), path.endsWith(".toml")));
    if (path.endsWith("items.toml"))
      new AlertDialog.Builder(this)
          .setTitle("Режим автора")
          .setMessage(
              "Файл содержит ответы. Подготовка банка должна проходить отдельно от учебной"
                  + " проверки.")
          .setNegativeButton("Отмена", null)
          .setPositiveButton("Открыть для редактирования", (d, w) -> open.run())
          .show();
    else open.run();
  }

  private void editFile(String path, String value, boolean writable) {
    LinearLayout p = dialogColumn();
    EditText edit = input(p, "fileText", path, value, true, false);
    edit.setTypeface(android.graphics.Typeface.MONOSPACE);
    edit.setTextSize(13);
    edit.setMinLines(14);
    edit.setEnabled(writable);
    ScrollView sc = new ScrollView(this);
    sc.addView(p);
    AlertDialog d =
        new AlertDialog.Builder(this)
            .setTitle(writable ? "Редактор TOML" : "Просмотр")
            .setView(sc)
            .setNegativeButton("Закрыть", null)
            .setNeutralButton("Копировать", (v, w) -> copy(edit.getText().toString()))
            .create();
    if (writable) d.setButton(-1, "Проверить и сохранить", (DialogInterface.OnClickListener) null);
    d.setOnShowListener(
        v -> {
          if (writable)
            d.getButton(-1)
                .setOnClickListener(
                    w ->
                        api(
                            "save",
                            object("path", path, "text", edit.getText().toString()),
                            r -> {
                              d.dismiss();
                              toast(r.optString("message"));
                              reload();
                            }));
        });
    d.show();
    d.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
  }

  private void library() {
    heading(
        "БИБЛИОТЕКА DPLEARN",
        "Учиться осмысленно",
        "Протоколы сессий, роли ИИ, модель компетентности и правила системы.");
    apiLater(
        "library",
        new JSONObject(),
        r -> {
          JSONArray files = array(r, "files");
          for (int i = 0; i < files.length(); i++) {
            String path = files.optString(i);
            button(
                content,
                path,
                false,
                () ->
                    api(
                        "document",
                        object("path", path),
                        doc -> showText(path, doc.optString("text"))));
          }
        });
  }

  /** Imported source data remains separate from the DPLearn competency/event engine. */
  /** Imported material is view-only; competency links are explicit, private sidecars. */
  private void showDpksSources() {
    if (busy) return;
    final String requestedSpace = space;
    showLoading(true);
    worker.execute(() -> {
      try {
        List<SourceBridge.Entry> entries = SourceBridge.list(engine.home, requestedSpace);
        Map<String, String> links = new HashMap<>();
        for (SourceBridge.Entry entry : entries) {
          String competency = SourceCompetencyLink.get(engine.home, requestedSpace, entry.name);
          if (competency != null) links.put(entry.name, competency);
        }
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          if (!requestedSpace.equals(space)) return;
          if (entries.isEmpty()) {
            toast("Материалов DPKS пока нет. Импортируйте JSON вручную.");
            return;
          }
          String[] labels = new String[entries.size()];
          for (int i = 0; i < labels.length; i++) {
            SourceBridge.Entry entry = entries.get(i);
            String competency = links.get(entry.name);
            labels[i] = entry.title + " · " + entry.section
                + (competency == null ? "" : " → " + competency);
          }
          new AlertDialog.Builder(this)
              .setTitle("Импортированные источники DPKS")
              .setItems(labels, (d, which) -> {
                SourceBridge.Entry entry = entries.get(which);
                showDpksEntry(entry, requestedSpace, links.get(entry.name));
              })
              .setNegativeButton("Закрыть", null)
              .show();
        });
      } catch (Exception e) {
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          error(e);
        });
      }
    });
  }

  private void showDpksEntry(SourceBridge.Entry entry, String requestedSpace,
                             String linkedCompetency) {
    if (busy || !requestedSpace.equals(space)) return;
    new AlertDialog.Builder(this)
        .setTitle(entry.title)
        .setMessage("Импортированный фрагмент · оригинал ещё не проверен в DPLearn.\n"
            + "Раздел: " + entry.section + "\nSHA-256: " + entry.originalSha
            + "\nКомпетенция: "
            + (linkedCompetency == null ? "не привязана" : linkedCompetency)
            + "\n\n" + entry.text
            + "\n\nПривязка — только ссылка для учёбы, не попытка и не оценка знаний.")
        .setNegativeButton("Закрыть", null)
        .setNeutralButton("Проверить в DPKS", (d, which) -> {
          Intent open = new Intent(Intent.ACTION_VIEW, android.net.Uri.parse(entry.anchor));
          open.setPackage("com.dpsmpx.dpks");
          try {
            startActivity(open);
          } catch (ActivityNotFoundException missing) {
            toast("Установите DPKS и проверьте наличие оригинала книги.");
          }
        })
        .setPositiveButton("Действия", (d, which) ->
            showDpksEntryActions(entry, requestedSpace, linkedCompetency))
        .show();
  }

  private void showDpksEntryActions(SourceBridge.Entry entry, String requestedSpace,
                                    String linkedCompetency) {
    if (busy || !requestedSpace.equals(space)) return;
    String[] actions = linkedCompetency == null
        ? new String[]{"Привязать к компетенции", "Удалить локальную копию"}
        : new String[]{"Изменить компетенцию", "Убрать привязку", "Удалить локальную копию"};
    new AlertDialog.Builder(this)
        .setTitle("Действия с материалом DPKS")
        .setItems(actions, (d, which) -> {
          if (which == 0) chooseDpksCompetency(entry, requestedSpace);
          else if (linkedCompetency != null && which == 1)
            clearDpksCompetency(entry, requestedSpace);
          else deleteDpksSource(entry, requestedSpace);
        })
        .setNegativeButton("Отмена", null)
        .show();
  }

  private void chooseDpksCompetency(SourceBridge.Entry entry, String requestedSpace) {
    if (busy || !requestedSpace.equals(space)) return;
    showLoading(true);
    worker.execute(() -> {
      try {
        JSONObject snapshot = engine.request("snapshot", object("space", requestedSpace));
        JSONArray competencies = snapshot.getJSONArray("competencies");
        String[] ids = new String[competencies.length()];
        String[] labels = new String[ids.length];
        for (int i = 0; i < ids.length; i++) {
          JSONObject item = competencies.getJSONObject(i);
          ids[i] = item.getString("id");
          labels[i] = item.optString("title", ids[i]) + " · " + ids[i];
        }
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          if (!requestedSpace.equals(space)) return;
          if (ids.length == 0) {
            toast("В этом пространстве ещё нет компетенций.");
            return;
          }
          new AlertDialog.Builder(this)
              .setTitle("Выберите компетенцию")
              .setItems(labels, (d, which) ->
                  new AlertDialog.Builder(this)
                      .setTitle("Связать материал с компетенцией?")
                      .setMessage(ids[which]
                          + "\n\nЭто только ручная ссылка на источник. "
                          + "Попытка, оценка и статус «освоено» не создаются.")
                      .setNegativeButton("Отмена", null)
                      .setPositiveButton("Связать", (confirm, button) ->
                          saveDpksCompetency(entry, requestedSpace, ids[which], ids))
                      .show())
              .setNegativeButton("Отмена", null)
              .show();
        });
      } catch (Exception e) {
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          error(e);
        });
      }
    });
  }

  private void saveDpksCompetency(SourceBridge.Entry entry, String requestedSpace,
                                  String competency, String[] knownCompetencies) {
    if (busy || !requestedSpace.equals(space)) return;
    showLoading(true);
    worker.execute(() -> {
      try {
        SourceCompetencyLink.bind(engine.home, requestedSpace, entry.name, competency,
            new HashSet<>(Arrays.asList(knownCompetencies)));
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          toast("Источник привязан без изменения оценки знаний");
          if (requestedSpace.equals(space)) showDpksSources();
        });
      } catch (Exception e) {
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          error(e);
        });
      }
    });
  }

  private void clearDpksCompetency(SourceBridge.Entry entry, String requestedSpace) {
    if (busy || !requestedSpace.equals(space)) return;
    showLoading(true);
    worker.execute(() -> {
      try {
        SourceCompetencyLink.clear(engine.home, requestedSpace, entry.name);
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          toast("Привязка удалена; исходный материал сохранён");
          if (requestedSpace.equals(space)) showDpksSources();
        });
      } catch (Exception e) {
        runOnUiThread(() -> {
          if (isDestroyed()) return;
          showLoading(false);
          error(e);
        });
      }
    });
  }

  private void deleteDpksSource(SourceBridge.Entry entry, String requestedSpace) {
    if (busy || !requestedSpace.equals(space)) return;
    new AlertDialog.Builder(this)
        .setTitle("Удалить импортированный фрагмент?")
        .setMessage("Удалятся копия и её привязка к компетенции только в DPLearn. "
            + "Оригинал DPKS и журнал учебных попыток не изменятся.")
        .setNegativeButton("Отмена", null)
        .setPositiveButton("Удалить", (ignored, confirm) -> {
          if (busy || !requestedSpace.equals(space)) return;
          showLoading(true);
          worker.execute(() -> {
            try {
              SourceBridge.delete(engine.home, requestedSpace, entry.name);
              runOnUiThread(() -> {
                if (isDestroyed()) return;
                showLoading(false);
                toast("Импортированный материал и привязка удалены");
                if (requestedSpace.equals(space)) showDpksSources();
              });
            } catch (Exception e) {
              runOnUiThread(() -> {
                if (isDestroyed()) return;
                showLoading(false);
                error(e);
              });
            }
          });
        })
        .show();
  }

  private void chooseSpace() {
    api(
        "init",
        new JSONObject(),
        r -> {
          JSONArray spaces = array(r, "spaces");
          String[] ids = new String[spaces.length()], titles = new String[spaces.length()];
          for (int i = 0; i < ids.length; i++) {
            ids[i] = spaces.optString(i);
            titles[i] =
                ids[i].equals("pilot")
                    ? "Пилот · Программирование, C++ и ИИ"
                    : ids[i].equals("personal") ? "Мои данные · своё пространство" : ids[i];
          }
          new AlertDialog.Builder(this)
              .setTitle("Пространство данных")
              .setItems(
                  titles,
                  (d, w) -> {
                    space = ids[w];
                    prefs().edit().putString("space", space).apply();
                    token = prefs().getString("token-" + space, "");
                    task = null;
                    screen = "home";
                    reload();
                  })
              .setNegativeButton("Отмена", null)
              .show();
        });
  }

  private LinearLayout dialogColumn() {
    LinearLayout p = new LinearLayout(this);
    p.setOrientation(LinearLayout.VERTICAL);
    p.setPadding(dp(22), dp(12), dp(22), dp(15));
    return p;
  }

  private void showText(String title, String value) {
    LinearLayout p = dialogColumn();
    TextView t = label(value, 14, false);
    t.setTextIsSelectable(true);
    p.addView(t);
    ScrollView sc = new ScrollView(this);
    sc.addView(p);
    new AlertDialog.Builder(this)
        .setTitle(title)
        .setView(sc)
        .setPositiveButton("Готово", null)
        .setNeutralButton("Копировать", (d, w) -> copy(value))
        .setNegativeButton(
            "Поделиться",
            (d, w) -> {
              Intent i = new Intent(Intent.ACTION_SEND);
              i.setType("text/plain");
              i.putExtra(Intent.EXTRA_TEXT, value);
              startActivity(Intent.createChooser(i, "Поделиться"));
            })
        .show();
  }

  private void copy(String value) {
    ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE))
        .setPrimaryClip(ClipData.newPlainText("DPlearn", value));
    toast("Скопировано");
  }

  @Override
  public void onBackPressed() {
    if (busy) return;
    if (!screen.equals("home")) {
      if (screen.equals("task")) {
        screen = "practice";
        reload();
      } else go("home");
    } else super.onBackPressed();
  }

  @Override
  protected void onSaveInstanceState(Bundle state) {
    super.onSaveInstanceState(state);
    state.putString("screen", screen);
    state.putString("selected", selected);
    state.putString("filter", filter);
    JSONObject drafts = new JSONObject();
    for (String key : fields.keySet()) {
      View v = fields.get(key);
      try {
        if (v instanceof EditText) drafts.put(key, ((EditText) v).getText().toString());
        else if (v instanceof Spinner) drafts.put(key, ((Spinner) v).getSelectedItemPosition());
      } catch (JSONException ignored) {
      }
    }
    state.putString("drafts", drafts.toString());
  }

  @Override
  protected void onDestroy() {
    super.onDestroy();
    worker.shutdown();
  }

  @Override
  protected void onActivityResult(int request, int result, Intent intent) {
    super.onActivityResult(request, result, intent);
    if (result != RESULT_OK || intent == null || intent.getData() == null) return;
    android.net.Uri uri = intent.getData();
    if (request == EXPORT) {
      api(
          "export",
          new JSONObject(),
          r -> {
            showLoading(true);
            worker.execute(
                () -> {
                  try (InputStream in = new FileInputStream(r.getString("path"));
                      OutputStream out = getContentResolver().openOutputStream(uri)) {
                    if (out == null) throw new IOException("Файл недоступен");
                    transfer(in, out, 64L * 1024 * 1024);
                    runOnUiThread(
                        () -> {
                          showLoading(false);
                          toast("Архив сохранён");
                        });
                  } catch (Exception e) {
                    runOnUiThread(
                        () -> {
                          showLoading(false);
                          error(e);
                        });
                  }
                });
          });
    } else if (request == IMPORT_SOURCE) {
      final String requestedSpace = space;
      showLoading(true);
      worker.execute(() -> {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
          SourceBridge.importSelected(in, engine.home, requestedSpace);
          runOnUiThread(() -> {
            if (isDestroyed()) return;
            showLoading(false);
            toast("Источник DPKS импортирован без оценки знаний");
            if (requestedSpace.equals(space)) showDpksSources();
          });
        } catch (Exception e) {
          runOnUiThread(() -> {
            if (isDestroyed()) return;
            showLoading(false);
            error(e);
          });
        }
      });
    } else if (request == IMPORT) {
      showLoading(true);
      worker.execute(
          () -> {
            try (InputStream in = getContentResolver().openInputStream(uri);
                OutputStream out = new FileOutputStream(new File(engine.home, "import.zip"))) {
              if (in == null) throw new IOException("Файл недоступен");
              transfer(in, out, 16L * 1024 * 1024);
              JSONObject r = engine.request("import", args());
              runOnUiThread(
                  () -> {
                    if (isDestroyed()) return;
                    showLoading(false);
                    space = r.optString("space");
                    prefs().edit().putString("space", space).apply();
                    task = null;
                    token = "";
                    screen = "home";
                    toast(r.optString("message"));
                    reload();
                  });
            } catch (Exception e) {
              runOnUiThread(
                  () -> {
                    showLoading(false);
                    error(e);
                  });
            }
          });
    }
  }

  private static void transfer(InputStream in, OutputStream out, long limit) throws IOException {
    byte[] b = new byte[8192];
    long count = 0;
    int n;
    while ((n = in.read(b)) != -1) {
      count += n;
      if (count > limit) throw new IOException("Превышен допустимый размер файла");
      out.write(b, 0, n);
    }
  }
}
