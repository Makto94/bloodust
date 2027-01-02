[BlooDust](../README.md)

# Your own project

Copy the folder [`template`](../template): a page, a form, a table and a test. Then run `blood pkg lock && blood run`. Its `package.blood`
is this, because Blood wants every permission of a dependency written down:

```blood
Package {
    name: "notes"
    entry: "notes.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
    deps: [
        Dep {
            name: "dust"
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.7", path: "dust" }
            caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
        }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "crypto.awslc", source: .Blood, allow_ffi: true, caps: [.Random] }
        Dep { name: "html", source: .Blood }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "tls", source: .Blood, caps: [.Fs] }
        Dep { name: "tls.awslc", source: .Blood, allow_ffi: true, caps: [.Fs, .Random] }
    ]
    grants: [
        Grant { via: ["dust", "bloodust"], source: .Git { url: "https://github.com/Makto94/bloodust.git", path: "bloodust" }, caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
        Grant { via: ["dust", "pg"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

To name something of the engine too, such as `bloodust.Options`, replace the first line of `grants` with this one in `deps`:

```blood
Dep { name: "bloodust", source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.7", path: "bloodust" }, caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
```

A whole program is a layer and a `main`:

```blood
layer Notes: dust.Site {
    fn routes(mut r: dust.Routes) {
        r.get("/") { c => try home(mut c) }
        r.health("/up")
    }
    fn statements() -> Vec<str> { ["SELECT count(*) FROM note"] }
    fn migrations() -> Vec<str> { ["CREATE TABLE note (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, text text NOT NULL)"] }
}

fn home(mut c: dust.Ctx) -> http.Response fails { dust.Stop } {
    http.Response.text(200, "${c.one<i64>("SELECT count(*) FROM note", [])?} notes")
}

fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks, crypto.awslc.Sys, crypto.awslc.Live, tls.awslc.Sys, tls.awslc.Live, Notes } { dust.run(dust.Settings {}) }
}
```

Variables: `DATABASE_URL`, `SECRET` (32 characters or more, the same on every server), `PORT` (8080), `HOST` (127.0.0.1; `0.0.0.0` in a
container), `WORKERS` (0). Everything else is in [`dust.Settings`](../dust/run.blood) and [`bloodust.Options`](../bloodust/engine.blood).
