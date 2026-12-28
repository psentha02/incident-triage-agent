// Runs the dashboard script against a stub DOM. Usage: node dashboard_harness.js <scenario>
const fs = require("fs");
const vm = require("vm");

const element = () => ({
  hidden: false, textContent: "", value: "", readOnly: false, disabled: false, dataset: {},
  append() {}, replaceChildren() {}, setAttribute() {}, addEventListener() {}, focus() {},
  querySelector: () => null,
});
const nodes = {};
const byId = (id) => (nodes[id] ||= element());
const reply = (status, body, delay = 0) =>
  new Promise((done) => setTimeout(() => done({ ok: status < 400, status, json: async () => body }), delay));
const routes = {
  "/tickets": () => reply(200, []),
  "/metrics": () => reply(200, { count: 0 }, 20),
  "/evals/report": () => reply(500, { detail: "boom" }),
  "/triage": () => reply(200, { id: 1 }, 50),
};
const context = vm.createContext({
  document: { getElementById: byId, createElement: element, activeElement: null },
  fetch: (path) => routes[path](),
  setInterval() {}, setTimeout,
});
const html = fs.readFileSync("static/index.html", "utf8");
vm.runInContext(html.split("<script>")[1].split("</script>")[0], context);
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

const scenarios = {
  async "eval-error"() {
    context.showView("performance");
    await wait(80);
    return Object.values(nodes).filter((n) => !n.hidden).map((n) => n.textContent).join("|");
  },
  async "typing-during-triage"() {
    const pending = context.submitIncident({ preventDefault() {} });
    const during = byId("report").readOnly;
    await pending;
    return { during, after: byId("report").readOnly };
  },
};
scenarios[process.argv[2]]().then((result) => console.log(JSON.stringify(result)));
