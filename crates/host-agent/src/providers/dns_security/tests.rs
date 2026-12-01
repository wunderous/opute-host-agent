use super::*;

/// A provider's DNS API for one zone, recording every change.
#[derive(Default)]
struct Fake {
    zone: String,
    records: Vec<(String, LiveCaa)>,
    next: u32,
    signing: Option<SigningState>,
    changes: Vec<String>,
    fail_create_after: Option<usize>,
}

impl Fake {
    fn new() -> Fake {
        Fake {
            zone: "example.com".into(),
            signing: Some(state(Signing::Off, "disabled", None)),
            ..Fake::default()
        }
    }
    fn add(&mut self, name: &str, tag: &str, value: &str) {
        self.next += 1;
        let caa = Caa {
            flags: 0,
            tag: tag.into(),
            value: value.into(),
        };
        self.records.push((
            name.into(),
            LiveCaa {
                id: format!("r{}", self.next),
                caa,
            },
        ));
    }
    fn at(&self, name: &str) -> Vec<String> {
        let mut v: Vec<_> = self
            .records
            .iter()
            .filter(|(n, _)| n == name)
            .map(|(_, r)| format!("{} {}", r.caa.tag, r.caa.value))
            .collect();
        v.sort();
        v
    }
}

fn state(signing: Signing, provider: &str, ds: Option<Ds>) -> SigningState {
    SigningState {
        signing,
        provider_status: provider.into(),
        ds,
    }
}

impl ZoneApi for Fake {
    fn zone_name(&mut self) -> Result<String, String> {
        Ok(self.zone.clone())
    }
    fn list_caa(&mut self, name: &str) -> Result<Vec<LiveCaa>, String> {
        Ok(self
            .records
            .iter()
            .filter(|(n, _)| n == name)
            .map(|(_, r)| r.clone())
            .collect())
    }
    fn create_caa(&mut self, name: &str, caa: &Caa) -> Result<(), String> {
        if let Some(left) = self.fail_create_after.as_mut() {
            if *left == 0 {
                return Err("create CAA record: Authentication error".into());
            }
            *left -= 1;
        }
        self.changes
            .push(format!("create {name} {} {}", caa.tag, caa.value));
        self.add(name, &caa.tag, &caa.value);
        Ok(())
    }
    fn delete_caa(&mut self, record: &LiveCaa) -> Result<(), String> {
        self.changes
            .push(format!("delete {} {}", record.caa.tag, record.caa.value));
        self.records.retain(|(_, r)| r.id != record.id);
        Ok(())
    }
    fn signing(&mut self) -> Result<SigningState, String> {
        Ok(self.signing.clone().unwrap())
    }
    fn turn_signing_on(&mut self) -> Result<SigningState, String> {
        self.changes.push("signing on".into());
        let ds = Ds {
            key_tag: 2371,
            algorithm: 13,
            digest_type: 2,
            digest: "ABCD".into(),
        };
        self.signing = Some(state(Signing::Pending, "pending", Some(ds)));
        self.signing()
    }
}

fn store() -> (tempfile::TempDir, Store) {
    let dir = tempfile::tempdir().unwrap();
    let store = Store::at(dir.path().join("dns-security"));
    (dir, store)
}

fn call(api: &mut Fake, store: &Store, op: &str, args: J) -> Result<J, String> {
    dispatch(
        api,
        store,
        &format!("{PREFIX}{op}"),
        args.as_object().unwrap(),
    )
}

#[test]
fn the_definition_has_five_operations_in_the_dns_zone_kind() {
    let ops = operations();
    let ids: Vec<_> = ops.iter().map(|o| o.id.as_str()).collect();
    assert_eq!(
        ids,
        [
            "opute.capability.dns-security.ensure-caa-records",
            "opute.capability.dns-security.get-caa-records",
            "opute.capability.dns-security.remove-caa-records",
            "opute.capability.dns-security.ensure-signing",
            "opute.capability.dns-security.get-signing-status",
        ]
    );
    let effects: Vec<_> = ops.iter().map(|o| o.effect.as_str()).collect();
    assert_eq!(
        effects,
        ["mutation", "read", "destructive", "mutation", "read"]
    );
    for op in &ops {
        assert_eq!(op.resource_kinds.to_vec(), ["dns-zone"]);
        let properties = op.input_schema.as_ref().unwrap()["properties"]
            .as_object()
            .unwrap();
        assert!(
            properties
                .keys()
                .all(|k| ["zone", "name", "issuers", "wildcardIssuers", "iodef"]
                    .contains(&k.as_str()))
        );
    }
    assert!(crate::resource::KNOWN_TYPES.contains(&"dns-zone"));
}

#[test]
fn ensure_writes_the_set_and_a_second_call_changes_nothing() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    let args = json!({"zone": "Example.com.", "issuers": ["letsencrypt.org", "pki.goog"],
                      "iodef": "mailto:security@example.com"});
    let out = call(&mut api, &store, "ensure-caa-records", args.clone()).unwrap();
    assert_eq!(out["changed"], true);
    assert_eq!(out["name"], "example.com");
    assert_eq!(
        api.at("example.com"),
        [
            "iodef mailto:security@example.com",
            "issue letsencrypt.org",
            "issue pki.goog"
        ]
    );
    api.changes.clear();
    let out = call(&mut api, &store, "ensure-caa-records", args).unwrap();
    assert_eq!(out["changed"], false);
    assert!(api.changes.is_empty(), "{:?}", api.changes);
}

#[test]
fn a_new_set_replaces_only_what_the_agent_wrote() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    call(
        &mut api,
        &store,
        "ensure-caa-records",
        json!({"zone": "example.com", "issuers": ["letsencrypt.org"]}),
    )
    .unwrap();
    api.changes.clear();
    call(
        &mut api,
        &store,
        "ensure-caa-records",
        json!({"zone": "example.com", "issuers": ["pki.goog"]}),
    )
    .unwrap();
    assert_eq!(
        api.changes,
        [
            "create example.com issue pki.goog",
            "delete issue letsencrypt.org"
        ]
    );
    assert_eq!(api.at("example.com"), ["issue pki.goog"]);
}

#[test]
fn a_foreign_record_is_refused_and_nothing_changes() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    api.add("example.com", "issue", "digicert.com");
    let e = call(
        &mut api,
        &store,
        "ensure-caa-records",
        json!({"zone": "example.com", "issuers": ["letsencrypt.org"]}),
    )
    .unwrap_err();
    assert!(
        e.contains("did not set (0 issue \"digicert.com\")") && e.contains("does not replace"),
        "{e}"
    );
    let e = call(
        &mut api,
        &store,
        "remove-caa-records",
        json!({"zone": "example.com"}),
    )
    .unwrap_err();
    assert!(e.contains("does not remove"), "{e}");
    assert!(api.changes.is_empty());
    let out = call(
        &mut api,
        &store,
        "get-caa-records",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    assert_eq!(out["records"][0]["setByAgent"], false);
}

#[test]
fn a_record_added_beside_the_agents_set_is_foreign() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    call(
        &mut api,
        &store,
        "ensure-caa-records",
        json!({"zone": "example.com", "issuers": ["letsencrypt.org"]}),
    )
    .unwrap();
    api.add("example.com", "issue", "digicert.com");
    api.changes.clear();
    assert!(call(
        &mut api,
        &store,
        "remove-caa-records",
        json!({"zone": "example.com"})
    )
    .is_err());
    assert!(api.changes.is_empty());
    let out = call(
        &mut api,
        &store,
        "get-caa-records",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    let marks: Vec<_> = out["records"]
        .as_array()
        .unwrap()
        .iter()
        .map(|r| (r["value"].clone(), r["setByAgent"].clone()))
        .collect();
    // sorted, whatever order the provider lists them in
    assert_eq!(
        marks,
        [
            (json!("digicert.com"), json!(false)),
            (json!("letsencrypt.org"), json!(true))
        ]
    );
}

#[test]
fn remove_deletes_the_agents_set_and_forgets_it() {
    let (mut api, (dir, store)) = (Fake::new(), store());
    let name = json!({"zone": "example.com", "name": "e2e-c9.example.com", "issuers": ["letsencrypt.org"]});
    call(&mut api, &store, "ensure-caa-records", name).unwrap();
    let file = dir
        .path()
        .join("dns-security/example.com/e2e-c9.example.com.json");
    assert!(file.exists());
    let out = call(
        &mut api,
        &store,
        "remove-caa-records",
        json!({"zone": "example.com", "name": "e2e-c9.example.com"}),
    )
    .unwrap();
    assert_eq!(out["changed"], true);
    assert!(api.at("e2e-c9.example.com").is_empty());
    assert!(!file.exists());
    let out = call(
        &mut api,
        &store,
        "remove-caa-records",
        json!({"zone": "example.com", "name": "e2e-c9.example.com"}),
    )
    .unwrap();
    assert_eq!(out["changed"], false);
}

#[test]
fn a_failed_write_keeps_what_was_written_as_the_agents() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    api.fail_create_after = Some(1);
    let args = json!({"zone": "example.com", "issuers": ["letsencrypt.org", "pki.goog"]});
    let e = call(&mut api, &store, "ensure-caa-records", args.clone()).unwrap_err();
    assert!(e.contains("Authentication error"), "{e}");
    assert_eq!(api.at("example.com"), ["issue letsencrypt.org"]);
    api.fail_create_after = None;
    call(&mut api, &store, "ensure-caa-records", args).unwrap();
    assert_eq!(
        api.at("example.com"),
        ["issue letsencrypt.org", "issue pki.goog"]
    );
}

#[test]
fn inputs_are_refused_before_any_change() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    let cases = [
        (
            json!({"zone": "other.org", "issuers": ["letsencrypt.org"]}),
            "is not served by this provider",
        ),
        (
            json!({"zone": "example.com", "name": "www.other.org", "issuers": ["letsencrypt.org"]}),
            "is not in zone",
        ),
        (
            json!({"zone": "example.com", "name": "*.example.com", "issuers": ["letsencrypt.org"]}),
            "is not a DNS name",
        ),
        (
            json!({"zone": "example.com", "issuers": []}),
            "must name 1 to 8",
        ),
        (
            json!({"zone": "example.com", "issuers": ["letsencrypt.org; validationmethods=dns-01"]}),
            "is not a DNS name",
        ),
        (
            json!({"zone": "example.com", "issuers": ["letsencrypt.org"], "iodef": "http://x.example"}),
            "iodef must be",
        ),
        (
            json!({"zone": "example.com", "issuers": ["letsencrypt.org"], "type": "MX"}),
            "does not take \"type\"",
        ),
    ];
    for (args, expected) in cases {
        let e = call(&mut api, &store, "ensure-caa-records", args.clone()).unwrap_err();
        assert!(e.contains(expected), "{args}: {e}");
    }
    let e = call(
        &mut api,
        &store,
        "ensure-signing",
        json!({"zone": "example.com", "name": "a.example.com"}),
    )
    .unwrap_err();
    assert!(e.contains("does not take"), "{e}");
    assert!(api.changes.is_empty());
}

#[test]
fn signing_turns_on_once_and_reports_the_registrar_step() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    let out = call(
        &mut api,
        &store,
        "get-signing-status",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    assert_eq!(out["status"], "off");
    assert!(out.get("ds").is_none());
    let out = call(
        &mut api,
        &store,
        "ensure-signing",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    assert_eq!(
        (out["status"].as_str(), out["changed"].as_bool()),
        (Some("pending"), Some(true))
    );
    assert_eq!(out["ds"]["record"], "example.com. IN DS 2371 13 2 ABCD");
    assert!(out["registrarStep"].as_str().unwrap().contains("registrar"));
    let out = call(
        &mut api,
        &store,
        "ensure-signing",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    assert_eq!(out["changed"], false);
    assert_eq!(api.changes, ["signing on"]);
    api.signing = Some(state(Signing::Active, "active", Some(Ds::default())));
    let out = call(
        &mut api,
        &store,
        "get-signing-status",
        json!({"zone": "example.com"}),
    )
    .unwrap();
    assert_eq!(out["status"], "active");
    assert!(out.get("registrarStep").is_none());
}

#[test]
fn signing_being_turned_off_is_not_reversed() {
    let (mut api, (_d, store)) = (Fake::new(), store());
    api.signing = Some(state(Signing::TurningOff, "pending-disabled", None));
    let e = call(
        &mut api,
        &store,
        "ensure-signing",
        json!({"zone": "example.com"}),
    )
    .unwrap_err();
    assert!(e.contains("being turned off"), "{e}");
    assert!(api.changes.is_empty());
}
