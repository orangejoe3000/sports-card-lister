/* Review sheet: edit prices and conditions, approve or skip each card, then submit.
 * With a Google Sheets tracker set up, Submit writes the approved cards to it.
 * Without one, Submit copies the approved cards so they can be pasted to Claude. */
(function () {
  "use strict";
  var HEADERS = ["Sold", "Sport", "Card", "Card #", "Condition", "Purchase", "Comp/Last Sold", "Listed", "Listing",
    "Total Sale Price", "Taxes", "Shipping Cost", "Listing Fees", "Notes", "Profit/Loss", "Date Listed", "Date Sold",
    "Days Listed", "Net Payout", "eBay Item ID", "Order #", "Source", "Grading Cost"];
  var SPORTS = ["Football", "Basketball", "Baseball", "Hockey", "Soccer", "Other"];
  var SHORT = { "Near Mint or Better": "Near Mint", "Excellent": "Excellent", "Very Good": "Very Good", "Poor": "Poor" };
  var B = JSON.parse(document.getElementById("cl-batch").textContent);
  var P = B.pricing, S = B.shipping, F = B.fees, T = B.tracker || {};
  var tracked = !!(T.enabled && T.spreadsheetId);
  var key = "card-lister-" + B.batchId, state = load() || {}, busy = false;
  var $ = function (id) { return document.getElementById(id); };

  function load() { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; } }
  function save() { try { localStorage.setItem(key, JSON.stringify(state)); } catch (e) { /* edits stay in memory */ } }
  function r2(n) { return Math.round((n + Number.EPSILON) * 100) / 100; }
  function money(n) { return (n < 0 ? "-$" : "$") + Math.abs(n).toFixed(2); }
  function box(c) { return document.querySelector('[data-card="' + c.id + '"]'); }
  function set(root, name, text) { var el = root.querySelector('[data-out="' + name + '"]'); if (el) el.textContent = text; }

  function parseComps(text) {
    return (String(text || "").match(/\d+(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?/g) || [])
      .map(function (x) { return parseFloat(x.replace(/,/g, "")); }).filter(function (n) { return n > 0; });
  }
  function median(a) {
    if (!a.length) return null;
    var s = a.slice().sort(function (x, y) { return x - y; }), m = Math.floor(s.length / 2);
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  // Same rule as suggest() in scripts/batch.py.
  function suggest(med) {
    var cap = med * 1.10 + 1e-9, best = 0, w = Math.floor(cap);
    [w - 1, w].forEach(function (n) {
      (n < 10 ? [0.49, 0.99] : [0.99]).forEach(function (c) { var p = r2(n + c); if (p > 0 && p <= cap && p > best) best = p; });
    });
    return r2(Math.max(best, P.floor));
  }

  function st(c) {
    var s = state[c.id] || (state[c.id] = {});
    if (s.comps == null) s.comps = (c.comps || []).map(function (n) { return n.toFixed(2); }).join(", ");
    if (s.price == null) s.price = c.price == null ? "" : c.price.toFixed(2);
    if (s.review == null) s.review = "pending";
    if (s.condition == null) s.condition = c.condition;
    if (s.purchase == null) s.purchase = "";
    if (s.source == null) s.source = "";
    return s;
  }
  function priceOf(s) { var t = String(s.price).replace(/[$,\s]/g, ""); return /^\d+(\.\d{1,2})?$/.test(t) ? parseFloat(t) : NaN; }

  function calc(c, price) {
    var env = S.envelope.enabled && !c.graded && price <= S.envelope.maxPrice, way = env ? S.envelope : S.mailer;
    var total = price + way.buyerPays, fee = total * F.percent + (total <= 10 ? F.perOrderSmall : F.perOrder);
    var offers = price >= P.bestOfferFrom && price > P.floor;
    return {
      ship: (way.buyerPays ? money(way.buyerPays) : "Free") + (env ? ", eBay Standard Envelope" : ", USPS Ground Advantage"),
      net: r2(total - fee - way.yourCost),
      bo: offers ? "on, accepts " + money(r2(price * P.autoAcceptPct)) + " and up, declines under " + money(Math.max(P.floor, r2(price * P.autoDeclinePct))) : "off",
      problem: price < P.floor ? "This is under your " + money(P.floor) + " minimum." : ""
    };
  }

  function render(c) {
    var root = box(c), s = st(c), price = priceOf(s), list = parseComps(s.comps), med = median(list);
    var out = isNaN(price) ? { ship: "–", net: null, bo: "–", problem: "Enter a price, or type the sold prices you see and one will be suggested." } : calc(c, price);
    set(root, "ship", out.ship); set(root, "bo", out.bo); set(root, "net", out.net == null ? "–" : money(out.net));
    set(root, "problems", out.problem);
    set(root, "median", med == null ? "No sold prices entered yet." : "Middle of " + list.length + " sale" + (list.length > 1 ? "s" : "") + ": " + money(med) + ". Suggested price: " + money(suggest(med)) + (list.length < 3 ? ". Fewer than 3 sales, so treat it as a guess." : "."));
    root.setAttribute("data-review", s.review);
    var ta = root.querySelector('[data-copy="desc"]'), pv = root.querySelector('[data-out="desc-preview"]');
    if (ta) {
      if (c._desc == null) c._desc = ta.value;
      var html = c.graded ? c._desc : c._desc.split("Ungraded – " + c.condition).join("Ungraded – " + s.condition);
      if (ta.value !== html || !pv.innerHTML) { ta.value = html; pv.innerHTML = html; }
    }
    return !out.problem;
  }

  function wire(c) {
    var root = box(c), s = st(c);
    root.querySelectorAll("[data-field]").forEach(function (el) {
      var f = el.getAttribute("data-field");
      if (f === "condition" && c.graded) { el.disabled = true; el.innerHTML = "<option>Graded</option>"; return; }
      el.value = s[f];
      el.addEventListener(el.tagName === "SELECT" ? "change" : "input", function () {
        s[f] = el.value;
        if (f === "price") s.typed = el.value.trim() !== "";
        if (f === "comps" && !s.typed) {
          var m = median(parseComps(s.comps));
          s.price = m == null ? (c.price == null ? "" : c.price.toFixed(2)) : suggest(m).toFixed(2);
          root.querySelector('[data-field="price"]').value = s.price;
        }
        save(); refresh();
      });
    });
    root.querySelectorAll("[data-copybtn]").forEach(function (b) {
      b.addEventListener("click", function () { var t = root.querySelector('[data-copy="' + b.getAttribute("data-copybtn") + '"]'); copy(t.value, function () { flash(b); }, function () { t.focus(); t.select(); }); });
    });
  }
  function flash(b) { var t = b.textContent; b.textContent = "Copied"; setTimeout(function () { b.textContent = t; }, 1200); }
  function copy(text, ok, fail) { try { navigator.clipboard.writeText(text).then(ok, fail); } catch (e) { fail(); } }
  function say(t) { $("cl-status").textContent = t; }

  function refresh() {
    var wait = 0, bad = 0, yes = 0;
    B.cards.forEach(function (c) { var ok = render(c), r = st(c).review; if (r === "pending") wait++; if (r === "approved") { yes++; if (!ok) bad++; } });
    var ready = !busy && !wait && !bad && yes > 0;
    $("cl-submit").disabled = $("cl-copy").disabled = !ready;
    if (!busy) say(wait ? wait + " still to review. Choose Approve or Skip on each card." : bad ? bad + " approved card" + (bad > 1 ? "s need" : " needs") + " a price fix." : !yes ? "Every card is skipped, so there is nothing to submit." : "Ready: " + yes + " approved." + (state._sent ? " Last submitted " + state._sent + "." : ""));
    return ready;
  }

  function approved() {
    return B.cards.filter(function (c) { return st(c).review === "approved"; }).map(function (c) {
      var s = st(c), m = median(parseComps(s.comps)), paid = parseFloat(String(s.purchase).replace(/[$,\s]/g, ""));
      return { id: c.id, title: c.title, player: c.player, sport: c.sport, cardNumber: c.cardNumber, condition: c.graded ? "" : s.condition,
        price: priceOf(s), comp: m == null ? null : r2(m), purchase: isNaN(paid) ? null : r2(paid), source: s.source || null, notes: c.notes || [] };
    });
  }
  function copyRows() {
    var text = "These are my approved cards for batch " + B.batchId + ":\n" + JSON.stringify({ batchId: B.batchId, cards: approved() });
    copy(text, function () { say("Copied. Paste it into your chat with Claude."); }, function () { $("cl-manual").hidden = false; $("cl-rows").value = text; $("cl-rows").select(); say("Copy the text below and paste it into your chat with Claude."); });
  }

  function norm(v) { return String(v == null ? "" : v).replace(/^#/, "").trim().toLowerCase(); }
  function yes(v) { return v === true || String(v).toUpperCase() === "TRUE"; }
  function payload(res) {
    if (res && res.payload && typeof res.payload === "object") return res.payload;
    try { return JSON.parse(((res && res.content) || []).filter(function (b) { return b.type === "text"; }).map(function (b) { return b.text; }).join("")); } catch (e) { return null; }
  }
  function tags(old, add) {
    var have = String(old || "").split("|").map(function (t) { return t.trim(); }).filter(Boolean);
    add.forEach(function (t) { if (have.indexOf(t) < 0) have.push(t); });
    return have.join(" | ");
  }
  function lastName(c) { return norm(c.player).split(/\s+/).pop(); }
  function rowFor(c, old) {
    var row = new Array(23).fill(null), empty = function (i) { return !old || old[i] == null || old[i] === ""; }; // null leaves a cell alone
    if (!old) { row[0] = false; row[2] = c.title; row[3] = /^\d+$/.test(norm(c.cardNumber)) ? Number(norm(c.cardNumber)) : String(c.cardNumber).replace(/^#/, ""); row[7] = false; }
    row[1] = SPORTS.indexOf(c.sport) >= 0 ? c.sport : "Other";
    if (c.condition) row[4] = SHORT[c.condition];
    if (c.purchase != null && empty(5)) row[5] = c.purchase;
    if (c.comp != null) row[6] = c.comp;
    row[8] = c.price;
    row[13] = tags(old && old[13], ["Batch " + B.batchId + "-" + c.id].concat(c.notes));
    if (c.source && empty(21)) row[21] = c.source;
    return row;                                    // O, R and S are formulas and stay null
  }

  async function submit() {
    if (!refresh()) return;
    if (!tracked) return copyRows();
    busy = true; $("cl-submit").disabled = true;
    var done = [], problem = "";
    try {
      say("Connecting to Google Sheets…");
      var mcp = window.claude && window.claude.use ? await window.claude.use("mcp") : null;
      if (!mcp) throw new Error("Google Sheets can't be reached from this page.");
      var call = function (tool, input) { input.spreadsheetId = T.spreadsheetId; return mcp.callTool("Google Sheets", tool, input, { cache: false }); };
      var tab = "'" + String(T.tab).replace(/'/g, "''") + "'!";
      var data = payload(await call("get_values", { range: tab + "A1:W" + T.lastRow })), rows = (data && data.values) || [];
      HEADERS.forEach(function (h, i) { if (String((rows[0] || [])[i] || "").trim() !== h) throw new Error("The tracker's column " + (i + 1) + " should be “" + h + "”. Nothing was written."); });
      var last = 1; rows.forEach(function (r, i) { if (i && String(r[2] || "").trim()) last = i + 1; });
      var next = last + 1, used = {}, list = approved();
      for (var k = 0; k < list.length; k++) {
        var c = list[k], tag = "Batch " + B.batchId + "-" + c.id, target = 0, second = 0;
        for (var j = 1; j < last; j++) {
          var r = rows[j] || [], same = norm(r[3]) === norm(c.cardNumber) && norm(r[2]).indexOf(lastName(c)) >= 0;
          var mine = String(r[13] || "").split("|").map(function (t) { return t.trim(); }).indexOf(tag) >= 0;
          if (used[j + 1] || yes(r[0])) continue;
          if (mine) { target = j + 1; break; }
          if (same && yes(r[7])) second = second || j + 1;
          else if (same && norm(r[2]) === norm(c.title) && !target) target = j + 1;
        }
        var old = target ? rows[target - 1] : null, n = target || next++;
        if (n > T.lastRow) throw new Error("The tracker is full (row " + T.lastRow + "). Copy the formulas further down, then raise lastRow in your settings.");
        used[n] = true;
        var vals = rowFor(c, old);
        if (!old && second) vals[13] = tags(vals[13], ["possible 2nd copy of row " + second]);
        say("Writing " + (k + 1) + " of " + list.length + "…");
        await call("update_values", { range: tab + "A" + n + ":W" + n, values: [vals] });
        done.push((old ? "Updated row " : "Added row ") + n + ": " + c.title);
      }
      state._sent = new Date().toLocaleString(); save();
    } catch (err) { problem = (err && err.message) || String((err && err.code) || err); }
    busy = false;
    var log = $("cl-log"); log.textContent = "";
    done.forEach(function (t) { var p = document.createElement("p"); p.textContent = t; log.appendChild(p); });
    refresh();
    say(problem ? problem + " " + (done.length ? done.length + " saved before it stopped; Submit again is safe." : "Nothing was saved.") + " You can also use Copy approved cards." : "Saved " + done.length + " to your tracker. Now tell Claude: “list them”.");
  }

  B.cards.forEach(wire);
  $("cl-submit").textContent = tracked ? "Submit to tracker" : "Submit (copies for Claude)";
  $("cl-copy").hidden = !tracked;
  $("cl-submit").addEventListener("click", submit);
  $("cl-copy").addEventListener("click", copyRows);
  refresh();
})();
