import unittest

from fakes import GatedClient
from test_gui_core import all_events, make, wait_done
from test_gui_server import Env

from magi.gui.core import Invalid, NotFound


def add(core, **kw):
    d = {"kind": "fact", "owner": "shared", "scope": "global", "content": "Gajiku Rp3.000.000 per bulan"}
    d.update(kw)
    return core.memory_add(d)


class MemoryApi(unittest.TestCase):
    def test_add_validates_and_lists(self):
        core, store, _ = make()
        m = add(core)["memory"]
        self.assertEqual((m["kind"], m["owner"], m["scope"], m["status"], m["source_text"]), ("fact", "shared", "global", "active", "ditambahkan manual"))
        for bad in ({"kind": "x"}, {"owner": "KAISAR"}, {"scope": "dunia"}, {"content": " "}, {"content": "a" * 601}):
            with self.assertRaises(Invalid, msg=str(bad)):
                add(core, **bad)
        with self.assertRaises(Invalid):
            add(core, scope="session")  # tanpa sesi aktif
        self.assertEqual(len(core.memories()), 1)
        self.assertEqual(core.memories(owner="REI"), [])
        with self.assertRaises(Invalid):
            core.memories(owner="KAISAR")

    def test_nothing_saved_automatically_from_user_messages(self):
        core, store, client = make()
        core.send("Gajiku Rp3.000.000 per bulan dan aku tidak mau berutang.")
        wait_done(core)
        facts = [m for m in store.list_memories() if m.kind == "fact"]
        self.assertEqual(facts, [])  # percakapan tidak otomatis menjadi fakta
        self.assertTrue(all(m.auto and m.kind == "note" for m in store.list_memories()))  # hanya catatan posisi otomatis

    def test_agent_claims_cannot_become_user_facts_but_user_text_can(self):
        core, store, _ = make()
        r = core.send("Aku punya kos Rp900.000.")
        wait_done(core)
        cid = core.history(r["session_id"])[0]["id"]
        ok = core.memory_add({"kind": "fact", "owner": "shared", "scope": "session", "content": "Kosku Rp900.000", "source_cycle": cid, "source_part": "user"})
        self.assertEqual(ok["memory"]["source_text"], f"dari pesanmu (sesi #{r['session_id']}, siklus 1)")
        self.assertEqual(ok["memory"]["session_id"], r["session_id"])
        with self.assertRaises(Invalid):
            core.memory_add({"kind": "fact", "owner": "shared", "scope": "session", "content": "klaim agen", "source_cycle": cid, "source_part": "A:REI"})
        note = core.memory_add({"kind": "note", "owner": "REI", "scope": "session", "content": "klaim agen", "source_cycle": cid, "source_part": "A:REI"})
        self.assertEqual(note["memory"]["owner"], "REI")
        for bad in ({"source_cycle": 99999, "source_part": "user"}, {"source_cycle": cid, "source_part": "A:KAISAR"}, {"source_cycle": True, "source_part": "user"},
                    {"source_cycle": cid, "source_part": "zzz"}):
            with self.assertRaises(Invalid, msg=str(bad)):
                core.memory_add({"kind": "note", "owner": "shared", "scope": "global", "content": "x", **bad})

    def test_edit_deactivate_reactivate_delete(self):
        core, store, _ = make()
        mid = add(core)["memory"]["id"]
        r = core.memory_update(mid, {"content": "Gajiku Rp4.000.000 per bulan"})
        self.assertEqual(r["memory"]["content"], "Gajiku Rp4.000.000 per bulan")
        self.assertEqual(core.memory_update(mid, {"status": "superseded"})["memory"]["status"], "superseded")
        self.assertEqual(core.memories(status="active"), [])
        self.assertEqual(len(core.memories(status="superseded")), 1)
        self.assertEqual(core.memory_update(mid, {"status": "active"})["memory"]["status"], "active")
        with self.assertRaises(Invalid):
            core.memory_update(mid, {"status": "hapus"})
        with self.assertRaises(Invalid):
            core.memory_update(mid, {"owner": "KAISAR"})
        self.assertIn("Percakapan sumbernya tidak berubah", core.memory_delete(mid)["note"])
        with self.assertRaises(NotFound):
            core.memory_delete(mid)
        with self.assertRaises(NotFound):
            core.memory_update(mid, {"content": "x"})
        with self.assertRaises(NotFound):
            core.memory_delete(True)

    def test_conflicts_are_reported_and_listed(self):
        core, store, _ = make()
        a = add(core)["memory"]["id"]
        r = add(core, content="Gajiku Rp4.000.000 per bulan")
        self.assertEqual([c["id"] for c in r["conflicts"]], [a])
        listed = {m["id"]: m for m in core.memories()}
        self.assertEqual(listed[a]["conflicts"], [r["memory"]["id"]])
        core.memory_update(a, {"status": "superseded"})  # pengguna memperbaiki konflik
        self.assertEqual([m["conflicts"] for m in core.memories(status="active")], [[]])

    def test_cycle_dict_exposes_synthesis_memory_ids_and_old_cycle_flag(self):
        core, store, _ = make()
        add(core, scope="global", content="Kos Rp900.000 per bulan")
        r = core.send("Berapa kos per bulan?")
        wait_done(core)
        c = core.history(r["session_id"])[0]
        self.assertTrue(c["has_synthesis"])
        self.assertEqual(c["synthesis"]["status"], "complete")
        self.assertEqual(len(c["synthesis"]["memory_ids"]), 1)
        self.assertTrue(all(len(x["memory_ids"]) == 1 for x in c["responses"]))
        evs = all_events(core, r["run_id"])
        self.assertEqual([e["stage"] for e in evs if e["t"] == "stage"], ["A", "B", "C"])
        self.assertTrue(any(e["t"] == "agent_start" and e["agent"] == "MAGI" and e["stage"] == "C" for e in evs))


class MemoryHttp(unittest.TestCase):
    def test_routes_need_auth_and_csrf_header_and_roundtrip(self):
        env = Env()
        try:
            body = {"kind": "fact", "owner": "shared", "scope": "global", "content": "Aku alergi udang"}
            self.assertEqual(env.req("POST", "/api/memory/add", body, cookie=False)[0], 403)
            self.assertEqual(env.req("POST", "/api/memory/add", body, headers={"X-Magi-Request": None})[0], 403)
            self.assertEqual(env.req("POST", "/api/memory/add", body, headers={"Origin": "http://evil.example"})[0], 403)
            st, j = env.js("POST", "/api/memory/add", body)
            self.assertEqual(st, 200)
            mid = j["memory"]["id"]
            st, j = env.js("GET", "/api/memory")
            self.assertEqual([m["content"] for m in j["memories"]], ["Aku alergi udang"])
            self.assertEqual(env.js("GET", "/api/memory", cookie=False)[0], 403)
            self.assertEqual(env.js("POST", "/api/memory/update", {"id": mid, "content": "Aku alergi kacang"})[0], 200)
            self.assertEqual(env.js("POST", "/api/memory/update", {"id": 999, "content": "x"})[0], 404)
            self.assertEqual(env.js("POST", "/api/memory/add", {**body, "content": ""})[0], 400)
            self.assertEqual(env.js("GET", "/api/memory?owner=KAISAR")[0], 400)
            self.assertEqual(env.js("POST", "/api/memory/delete", {"id": mid})[0], 200)
            self.assertEqual(env.js("POST", "/api/memory/delete", {"id": mid})[0], 404)
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()


class ScopeToPayload(unittest.TestCase):
    """Dari penyimpanan lewat API GUI sampai payload permintaan sesi baru (jalur sama dengan --debug-payload)."""

    PREF = "Aku lebih suka jawaban ringkas dengan nada formal."

    def run_new_session(self, core, sink, text="Gaya menjawab apa yang sudah kusimpan?"):
        core.new_session()
        core.send(text)
        wait_done(core)
        return [p for p in sink if p["cycle_id"] == max(q["cycle_id"] for q in sink)]

    def make(self):
        sink = []
        core, store, client = make()
        core.payload_sink = sink.append
        return core, store, sink

    def test_global_preference_reaches_every_request_of_a_new_session(self):
        core, store, sink = self.make()
        core.send("halo"); wait_done(core)  # sesi 1 aktif, tempat ingatan disimpan
        m = add(core, content=self.PREF, scope="global")["memory"]
        calls = self.run_new_session(core, sink)
        self.assertEqual(len(calls), 7)
        self.assertEqual(m["scope"], "global")
        for p in calls:
            self.assertIn("jawaban ringkas dengan nada formal", p["messages"][1]["content"])
            self.assertIn(m["id"], p["memory_ids"])

    def test_session_scoped_preference_does_not_reach_a_new_session(self):
        core, store, sink = self.make()
        core.send("halo"); wait_done(core)
        m = add(core, content=self.PREF, scope="session")["memory"]
        self.assertEqual(m["session_id"], core.session_id)
        calls = self.run_new_session(core, sink)
        self.assertTrue(all("jawaban singkat" not in p["messages"][1]["content"] and not p["memory_ids"] for p in calls))

    def test_existing_scope_is_never_changed_without_user_action(self):
        core, store, sink = self.make()
        core.send("halo"); wait_done(core)
        m = add(core, content=self.PREF, scope="session")["memory"]
        for _ in range(2):
            self.run_new_session(core, sink)
        again = store.get_memory(m["id"])
        self.assertEqual((again.scope, again.session_id), ("session", m["session_id"]))
        core.memory_update(m["id"], {"scope": "global"})  # hanya lewat tindakan pengguna
        self.assertEqual(store.get_memory(m["id"]).scope, "global")

    def test_api_requires_an_explicit_valid_scope(self):
        core, store, _ = make()
        for bad in (None, "", "semua", "Global"):
            with self.assertRaises(Invalid, msg=str(bad)):
                core.memory_add({"kind": "fact", "owner": "shared", "scope": bad, "content": "x"})
