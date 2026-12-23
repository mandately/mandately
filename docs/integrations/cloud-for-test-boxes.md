# Cloud for test boxes

Test boxes run in your cloud: Hetzner, AWS or Azure. The rule is `connections.yml` `cloud`. Your cloud's credentials
and `MANDATELY_BOX_KEY`, the SSH key that reaches each box, are keys on the machine, never in the file.

The `cloud:` section is optional. With it, each pass of `mand watch` checks the pull requests whose issue asks for a
check on a test box, as the [Minter](../agents-and-automation/roles/minter.md) page says. It needs `writes: true` here and for the board.

```yaml title=".mandately/connections.yml"
cloud:
  kind: hetzner
  writes: true
  firewall: 1234567
  web: web:3000
  env_file: test.env
  cost: acme-test-boxes
```

## Its settings

| setting | what it is |
|---|---|
| `kind` | the cloud your test boxes run in: `hetzner`, `aws` or `azure`. To add another, read [Write another cloud](https://github.com/mandately/mandately/blob/main/src/mandately/adapters/README.md#write-another-cloud) |
| `writes` | `false` until you want boxes; `true` lets Mandately start boxes, run the checks on them, post the verdicts and delete the boxes |
| `compose` | your compose file's path in the repository; else the first of `compose.yml`, `compose.yaml`, `docker-compose.yml` and `docker-compose.yaml` |
| `web` | the service and port the shots read, as `<service>:<port>`, such as `web:3000`; else the first port a service publishes on a fixed host port. With `setup`, the port is the one on the box's own loopback address |
| `env_file` | a test env file in your repository, which Compose reads on the box, and which gives the compose file's variables; else they come from the `.env` beside it. A key named like a credential with a value in it stops the check, because secrets never go to a box |
| `idle_hours` | how long a box may sit unused before it is deleted; 1 unless you say otherwise |
| `max_hours` | how old a box may get before it is deleted, used or not; 48 unless you say otherwise |
| `max_boxes` | how many boxes may run at once; 2 unless you say otherwise |
| `cost` | the cost tag on every box, so your cloud's bill groups the boxes under it; `mandately-test-boxes` unless you say otherwise. Letters, digits, `-`, `_` and `.`, at most 63 characters |
| `setup` | for boxes made from your own machine image, which already holds your services: the command that readies a box for a check. It runs as root in the commit's folder. With it, no compose file is read, so leave out `compose` and `env_file`. Read [A box made from your own image](../work-and-ships/test-boxes.md#a-box-made-from-your-own-image) |
| `folder` | with `setup`: the absolute path on the box where `verify` runs, such as `/srv/app`; else the commit's folder |
| `setup_timeout` | with `setup`: the seconds it may run, from 60 to 7,200; 1,800 unless you say otherwise |
| `merged` | `true` checks each pull request merged onto its base branch as that branch is at the check, rather than its latest commit alone; `false` unless you say otherwise |
| `carry` | `true` lets a box check that passed count for a commit that only brings the pull request up to date with its base: its own files, `verify`, `shots` and `recheck` the same. Read [A pass carries over an update](../work-and-ships/test-boxes.md#a-pass-carries-over-an-update). `false` checks every commit on a box; `true` unless you say otherwise |
| `reruns` | failed checks that run again and are no FAIL: rows of `name`, `match`, and optionally `unless`, `after_min`, `times`, `then` and `only` (`candidate` or `change`: only on that kind of box). Read [A failed check that runs again](../work-and-ships/test-boxes.md#a-failed-check-that-runs-again). None unless you name them |
| `hold_hours` | how long a person's `ready` holds a box for their look, from when it is up; 4 unless you say otherwise. Read [Hold a box for a look](../work-and-ships/test-boxes.md#hold-a-box-for-a-look) |
| `grace_hours` | how long after the reminder that a hold ran out the box goes down; 1 unless you say otherwise |
| `look` | a sentence on how a person reaches a box, said when it is theirs. `{name}`, `{id}`, `{address}` and `{issue}` are filled in; without it, the line names the box |
| `repos` | the repositories your `setup` or compose file readies, as owner/name, each one that `git.repos` lists. A pull request in another repository gets no box check: no box starts for it, its issue says why once, and its merge check waits for none. A filing is asked for no check of such a change. Every repository `git.repos` lists unless you say otherwise. Read [A repository no box readies](../work-and-ships/test-boxes.md#a-repository-no-box-readies) |
| `before` | `true` frames a visual change's shots at its base commit too, before its own, so its look shows each frame beside the frame before and compares them pixel by pixel. Each such check readies its box twice, and a `setup` then runs on a box it readied before. Without it, a look compares its frames with those its last look was answered on. `false` unless you say otherwise. Read [The look kit](../work-and-ships/test-boxes.md#the-look-kit) |
| `tokens` | the path of your design tokens' file in the repository, such as `design/tokens.json`. The shots name each colour a frame uses that the file does not hold. Without it, no colour is measured |
| `grid` | your spacing unit in pixels, 1 to 64. The shots name each margin, padding and gap that is not a multiple of it; 4 unless you say otherwise |
| `parts` | the checks a pull request runs by the paths it touches: rows of `paths` and `issues`. Each path pattern reads as [`go_paths`](../reviews/the-owners-paths.md#go-paths) do, such as `api:app/*`. A pull request that touches one runs each issue's own `fixture` and `verify` as a part of its box check, once, even when its own issue asks for no check. A filing whose scope covers those paths is never asked for those checks. None unless you name them. Read [Checks a path runs](../work-and-ships/test-boxes.md#checks-a-path-runs) |
| `unboxed` | the paths no box check reads, such as `docs/*`, each read as [`go_paths`](../reviews/the-owners-paths.md#go-paths) do. A pull request that touches only these adds no check by its paths, neither a `parts` row nor its issue's `verify_with`. Its issue's own `verify`, `fixture` or `shots` still runs, and its merge check waits for it. A filing is asked for no other issue's check by these paths. The entries read in order, and the last that matches a path decides: one that starts with `!`, such as `!docs/box-setup.md`, puts back a path an earlier entry took out. Every path may ask for a check unless you name them. Read [Paths no box check reads](../work-and-ships/test-boxes.md#paths-no-box-check-reads) |

Mandately reaches each box over SSH with the key in `MANDATELY_BOX_KEY`, and labels each box with its cost tag and
the time it is deleted. How to make the key and let only that machine in is on
[Test boxes](../work-and-ships/test-boxes.md#reach-the-boxes).

## Each cloud's own settings

A cloud connection takes settings of its own beside these, for where its boxes run. Its credentials are read on the
machine, like every other token.

### Hetzner

| setting | what it is |
|---|---|
| `type` | the server type, or a list of them, tried in order while Hetzner has none free; `cx33` unless you say otherwise |
| `location` | the location, or a list of them, tried in order for each server type; `hel1` unless you say otherwise |
| `image` | the image; `ubuntu-24.04` unless you say otherwise |
| `firewall` | the id of your firewall that lets the watch's machine reach port 22 |
| `network` | the id of your private network, for `address: private` |
| `address` | `public`, where each server gets a public IPv4 address, or `private`, where the watch reaches each server in `network`; `public` unless you say otherwise |

Hetzner bills a server that is off in full. A person's own box stopped outside its hours keeps its disk here too, but
it saves money only on AWS and Azure.

### AWS

| setting | what it is |
|---|---|
| `region` | the region, such as `eu-central-1`; else `AWS_REGION` on the machine |
| `type` | the instance type, or a list of them, tried in order while EC2 has no capacity; `m7a.xlarge` unless you say otherwise |
| `image` | an AMI id, or the tags of your own image, such as `{tags: [role=test-box, golden]}`: the newest available image of yours that carries every tag, read again for each box. A tag without `=` matches any value. Else the newest Ubuntu 24.04 image Canonical publishes in the region |
| `subnet` | the subnet, or a list of them, tried in order for each instance type; else your default VPC's. A team's Mac runs in the first one in its host's zone ([the Minter](../work-and-ships/test-boxes.md#a-team-s-mac)) |
| `security_group` | your security group that lets the watch's machine reach port 22 |
| `address` | `public` or `private`, as for Hetzner; `public` unless you say otherwise |
| `disk_gb` | each box's disk, in GB; 80 unless you say otherwise, and never less than the image's own disk |

A test box that shuts itself down is terminated, so it never sits stopped with a disk you pay for. A person's own box
stops instead and keeps its disk, which is all a stopped instance costs. The login needs `ec2:StopInstances` and
`ec2:StartInstances` for it.

### Azure

| setting | what it is |
|---|---|
| `subscription` | the subscription's id |
| `resource_group` | the resource group the boxes go in |
| `location` | its region, such as `westeurope` |
| `subnet` | the resource id of your subnet the boxes join. Its network security group lets the watch's machine reach port 22 |
| `size` | the machine size, or a list of them, tried in order while Azure has none free; `Standard_D4as_v5` unless you say otherwise |
| `image` | the image as publisher:offer:sku:version; `Canonical:ubuntu-24_04-lts:server:latest` unless you say otherwise |
| `address` | `public` or `private`, as for Hetzner; `public` unless you say otherwise |
| `disk_gb` | each box's disk, in GB; 80 unless you say otherwise |

Each box's network interface, public address and disk go when the box goes. A person's own box is deallocated
outside its hours: its disk and its address stay, and they are all it costs then.

## Tokens

A credential is never in `connections.yml`. Mandately reads each one on the machine that runs the watch and sends it
only to its cloud:

| token | its host |
|---|---|
| `HCLOUD_TOKEN`: a read and write token of the project your boxes run in. An alerts source's `server` reads the same token, so your boxes and that server share one project | `api.hetzner.cloud` |
| `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, with `AWS_SESSION_TOKEN` for temporary keys: they may run, describe, stop, start and terminate instances and describe images | EC2 in the region `cloud.region` names |
| `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET`, a service principal that may manage, deallocate and start virtual machines, and manage network interfaces and public addresses in the resource group, and join the subnet | its secret to `login.microsoftonline.com`, its token to `management.azure.com` |
| `MANDATELY_BOX_KEY`, the path to the SSH key that reaches your test boxes, with its public key beside it; else `~/.ssh/mandately_boxes` | each test box |
