// hgrd: agent colors. Opened from the command palette: opens hgrd's color page
// in the browser (pick each agent's colour; panes repaint in both herdrs), then closes itself.

import { View, div } from "gpui-kit";
import { exec, home, props, closeOverlay, checking } from "herdr";

export default class HgrdColors extends View {
  init(_props, cx) {
    if (checking()) return;
    cx.spawn(async (cx) => {
      const r = await exec("hgrd", ["colors", "--bg", "--host", "app"], { timeout: 20000 });
      if (r.code !== 0) await exec(`${home()}/.local/bin/hgrd`, ["colors", "--bg", "--host", "app"], { timeout: 20000 });
      closeOverlay(props()?.overlay);
    });
  }

  render(_cx) {
    return div();
  }
}
