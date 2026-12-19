package org.example.qualification;
public class MainActivity extends android.app.Activity {
  protected void onCreate(android.os.Bundle state) {
    super.onCreate(state);
    android.widget.TextView label = new android.widget.TextView(this);
    label.setText("DROIDFORGE_QUALIFIED");
    setContentView(label);
    android.util.Log.i("QualificationFixture", "DROIDFORGE_QUALIFIED");
  }
}
