package io.github.dpsmpx.dplearn;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.View;

/** Resolution-independent Frutiger Aero scenery and crisp navigation symbols. */
final class Aero {
  static final int INK = Color.rgb(22, 65, 80), MUTED = Color.rgb(68, 106, 117);
  static final int BLUE = Color.rgb(0, 126, 166), GREEN = Color.rgb(43, 142, 87);

  static int dp(Context c, float n) {
    return Math.round(n * c.getResources().getDisplayMetrics().density);
  }

  static GradientDrawable glass(int top, int bottom, float radius, Context c) {
    GradientDrawable d =
        new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[] {top, bottom});
    d.setCornerRadius(dp(c, radius));
    d.setStroke(dp(c, 1), 0xbaffffff);
    return d;
  }

  static final class Landscape extends View {
    final Paint p = new Paint(3);
    final Path path = new Path();
    Shader sky, glow, hill, water;
    final Shader[] bubbles = new Shader[9];

    Landscape(Context c) {
      super(c);
      setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override
    protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
      float w = width, h = height;
      if (w <= 0 || h <= 0) return;
      sky =
          new LinearGradient(
              0,
              0,
              0,
              h,
              new int[] {0xffa9e4f5, 0xffe3f5f5, 0xffd9eee7},
              null,
              Shader.TileMode.CLAMP);
      glow =
          new RadialGradient(
              w * .85f,
              h * .10f,
              w * .50f,
              new int[] {0xeeffffff, 0x00ffffff},
              null,
              Shader.TileMode.CLAMP);
      hill =
          new LinearGradient(
              0, h * .60f, w, h, new int[] {0x5069ba67, 0x186bd6ba}, null, Shader.TileMode.CLAMP);
      water = new LinearGradient(0, h * .8f, 0, h, 0x307cd6ee, 0x509bcdda, Shader.TileMode.CLAMP);
      for (int i = 0; i < 9; i++) {
        float x = w * (.10f + ((i * 37) % 87) / 100f),
            y = h * (.08f + ((i * 19) % 78) / 100f),
            r = w * (.018f + (i % 3) * .013f);
        bubbles[i] =
            new RadialGradient(
                x - r * .3f,
                y - r * .4f,
                r * 1.5f,
                new int[] {0x55ffffff, 0x10ffffff, 0x60ffffff},
                null,
                Shader.TileMode.CLAMP);
      }
    }

    void oval(Canvas c, float x, float y, float w, float h, int color) {
      p.setShader(null);
      p.setColor(color);
      c.drawOval(x, y, x + w, y + h, p);
    }

    @Override
    protected void onDraw(Canvas c) {
      float w = getWidth(), h = getHeight();
      p.setShader(sky);
      c.drawPaint(p);
      p.setShader(glow);
      c.drawRect(0, 0, w, h, p);
      oval(c, w * .06f, h * .12f, w * .48f, h * .045f, 0x45ffffff);
      oval(c, w * .18f, h * .10f, w * .20f, h * .07f, 0x45ffffff);
      path.reset();
      path.moveTo(0, h * .66f);
      path.cubicTo(w * .32f, h * .47f, w * .57f, h * .83f, w, h * .61f);
      path.lineTo(w, h);
      path.lineTo(0, h);
      path.close();
      p.setShader(hill);
      c.drawPath(path, p);
      path.reset();
      path.moveTo(0, h * .86f);
      path.cubicTo(w * .4f, h * .7f, w * .7f, h * .81f, w, h * .73f);
      path.lineTo(w, h);
      path.lineTo(0, h);
      path.close();
      p.setShader(water);
      c.drawPath(path, p);
      for (int i = 0; i < 9; i++) {
        float x = w * (.10f + ((i * 37) % 87) / 100f),
            y = h * (.08f + ((i * 19) % 78) / 100f),
            r = w * (.018f + (i % 3) * .013f);
        p.setShader(bubbles[i]);
        c.drawCircle(x, y, r, p);
        p.setShader(null);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(1);
        p.setColor(0x90ffffff);
        c.drawCircle(x, y, r, p);
        p.setStyle(Paint.Style.FILL);
      }
    }
  }

  static final class Orb extends View {
    final Paint p = new Paint(3);
    final Path q = new Path();
    final String symbol;
    final Shader fill =
        new LinearGradient(
            0,
            8,
            0,
            94,
            new int[] {0xff77e4f4, 0xff099bc3, 0xff087797},
            null,
            Shader.TileMode.CLAMP);
    final Shader shine =
        new LinearGradient(0, 8, 0, 55, 0xeeffffff, 0x10ffffff, Shader.TileMode.CLAMP);

    public Orb(Context c) {
      this(c, "leaf");
    }

    Orb(Context c, String symbol) {
      super(c);
      this.symbol = symbol;
      setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override
    protected void onDraw(Canvas canvas) {
      float size = Math.min(getWidth(), getHeight());
      canvas.save();
      canvas.translate((getWidth() - size) / 2, (getHeight() - size) / 2);
      canvas.scale(size / 100, size / 100);
      p.setShader(fill);
      canvas.drawCircle(50, 50, 45, p);
      p.setShader(shine);
      canvas.drawOval(15, 9, 85, 54, p);
      p.setShader(null);
      p.setColor(Color.WHITE);
      p.setStyle(Paint.Style.STROKE);
      p.setStrokeWidth(5);
      p.setStrokeCap(Paint.Cap.ROUND);
      p.setStrokeJoin(Paint.Join.ROUND);
      switch (symbol) {
        case "home":
          q.reset();
          q.moveTo(28, 49);
          q.lineTo(50, 29);
          q.lineTo(73, 49);
          q.moveTo(34, 47);
          q.lineTo(34, 71);
          q.lineTo(66, 71);
          q.lineTo(66, 47);
          canvas.drawPath(q, p);
          break;
        case "map":
          canvas.drawLine(30, 32, 70, 50, p);
          canvas.drawLine(30, 70, 70, 50, p);
          canvas.drawCircle(28, 30, 7, p);
          canvas.drawCircle(72, 50, 7, p);
          canvas.drawCircle(28, 72, 7, p);
          break;
        case "play":
          q.reset();
          q.moveTo(40, 30);
          q.lineTo(71, 50);
          q.lineTo(40, 71);
          q.close();
          canvas.drawPath(q, p);
          break;
        case "journal":
          canvas.drawRoundRect(31, 25, 70, 76, 5, 5, p);
          canvas.drawLine(42, 40, 60, 40, p);
          canvas.drawLine(42, 51, 60, 51, p);
          canvas.drawLine(42, 62, 55, 62, p);
          break;
        case "leaf":
          q.reset();
          q.moveTo(28, 72);
          q.cubicTo(17, 38, 42, 22, 76, 25);
          q.cubicTo(77, 60, 58, 79, 28, 72);
          q.moveTo(28, 72);
          q.lineTo(62, 40);
          canvas.drawPath(q, p);
          break;
        default:
          canvas.drawCircle(31, 50, 3, p);
          canvas.drawCircle(50, 50, 3, p);
          canvas.drawCircle(69, 50, 3, p);
      }
      p.setStyle(Paint.Style.FILL);
      canvas.restore();
    }
  }
}
