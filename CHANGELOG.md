# Changelog

## [0.2.1](https://github.com/opencadc/perfpulse/compare/v0.2.0...v0.2.1) (2026-12-31)


### Features

* gate releases on pending fixes and refresh dependencies nightly ([e5f9367](https://github.com/opencadc/perfpulse/commit/e5f9367d3f47d732956bb8c32d6e3d54d70da8c1))


### Bug Fixes

* **ci:** commit only uv.lock and the Dockerfile in the nightly refresh ([e1fc568](https://github.com/opencadc/perfpulse/commit/e1fc568aac7aa5f31f1e4bc76600f67df8e2ec8a))
* **deps:** nightly refresh ([12293c1](https://github.com/opencadc/perfpulse/commit/12293c1c00c2c505f14a8d09a13a4606ecfa49c4))

## [0.2.0](https://github.com/opencadc/perfpulse/compare/v0.1.24...v0.2.0) (2026-12-29)


### ⚠ BREAKING CHANGES

* the k6 runner, both charts, the direct Kubernetes and Kueue surfaces, benchmark campaigns and the perfpulse dashboard are removed.

### Features

* **chart:** run every probe once under helm test ([2caec8d](https://github.com/opencadc/perfpulse/commit/2caec8d52213a31147745283f251ab2203b83aa5))
* copy release images to images.canfar.net/skaha for sessions ([39449d3](https://github.com/opencadc/perfpulse/commit/39449d3fb2153f0c334e71660b3b5357c5c20160))
* rewrite perfpulse as a Python OpenTelemetry probe runner ([#34](https://github.com/opencadc/perfpulse/issues/34)) ([c725b21](https://github.com/opencadc/perfpulse/commit/c725b212d5f90cb7e1c1bfb0c62748ec8df7a0a3))
* run session probes through the canfar client ([8ea11f6](https://github.com/opencadc/perfpulse/commit/8ea11f64235142fe468bfe5175ac545d500a1895))
* time session launches and run spot checks as cluster Jobs ([b315027](https://github.com/opencadc/perfpulse/commit/b3150275b7fbb86a27416c64164b5d06034b1adc))


### Bug Fixes

* **chart:** default image tag carries the v prefix ([3ea5c32](https://github.com/opencadc/perfpulse/commit/3ea5c32c913cff0e8f3a42889fdb7a2decd0ba75))
* **chart:** launch sessions from a private images.canfar.net copy ([c4ea82f](https://github.com/opencadc/perfpulse/commit/c4ea82f3e467b19f4ac97e2ffcfaf27fdef1de98))
* **chart:** pass the probe's grace to the runner ([d0338dc](https://github.com/opencadc/perfpulse/commit/d0338dc738293e87fc984a207b5ad897f7e295c3))


### Documentation

* add the observability work package ([d973682](https://github.com/opencadc/perfpulse/commit/d973682be6823233cc8748b01521d3d4a7f77cf3))

## [0.1.24](https://github.com/opencadc/perfpulse/compare/v0.1.23...v0.1.24) (2026-06-24)


### Features

* 30s HTTP timeouts, cron duration threshold, and dashboard fixes ([1739dc9](https://github.com/opencadc/perfpulse/commit/1739dc901a774674328575e4f5d6e4d7ca891407))

## [0.1.23](https://github.com/opencadc/perfpulse/compare/v0.1.22...v0.1.23) (2026-06-24)


### Bug Fixes

* **helm:** use bitnamilegacy/kubectl for cron gate init image ([18490b2](https://github.com/opencadc/perfpulse/commit/18490b24cd83bddfbaf50ae85ba6b59339515a78))

## [0.1.22](https://github.com/opencadc/perfpulse/compare/v0.1.21...v0.1.22) (2026-06-24)


### Features

* cron gate preempt, Grafana dashboard ConfigMap, and legacy TestRun cleanup ([c8d0c61](https://github.com/opencadc/perfpulse/commit/c8d0c6195da0300793ab1f0df5ac0fcc4fd97a93))

## [0.1.21](https://github.com/opencadc/perfpulse/compare/v0.1.20...v0.1.21) (2026-06-24)


### Features

* simplify benchmark lifecycle ([cb7060a](https://github.com/opencadc/perfpulse/commit/cb7060a481ab252f1da99971ee7cde94fd32471e))

## [0.1.20](https://github.com/opencadc/perfpulse/compare/v0.1.19...v0.1.20) (2026-06-18)


### Bug Fixes

* sequential multi-surface Skaha auth, Kueue admission refresh, and maxDuration ([#28](https://github.com/opencadc/perfpulse/issues/28)) ([4acd53c](https://github.com/opencadc/perfpulse/commit/4acd53cbf78fa2f324b251454818f185fc29a678))

## [0.1.19](https://github.com/opencadc/perfpulse/compare/v0.1.18...v0.1.19) (2026-06-18)


### Bug Fixes

* refresh Job status during completion polling ([#26](https://github.com/opencadc/perfpulse/issues/26)) ([0b16943](https://github.com/opencadc/perfpulse/commit/0b16943ca7d4ade0f7f1b0e0ea79815a0f0316aa))

## [0.1.18](https://github.com/opencadc/perfpulse/compare/v0.1.17...v0.1.18) (2026-06-18)


### Bug Fixes

* use zero-based k6 iteration for sequential benchmark surfaces ([#24](https://github.com/opencadc/perfpulse/issues/24)) ([befd561](https://github.com/opencadc/perfpulse/commit/befd561192f7fa0c660b836cdcd44a060397b9d6))

## [0.1.17](https://github.com/opencadc/perfpulse/compare/v0.1.16...v0.1.17) (2026-06-18)


### Features

* run cron and benchmark as single sequential TestRuns ([1dd08bb](https://github.com/opencadc/perfpulse/commit/1dd08bb192b4d2ce028a763c2f4e52679293dd5f))
* single sequential TestRun per cron tick and benchmark campaign ([b479c5f](https://github.com/opencadc/perfpulse/commit/b479c5fdf9eac7baed0341145f952eabb9236cac))

## [0.1.16](https://github.com/opencadc/perfpulse/compare/v0.1.15...v0.1.16) (2026-06-18)


### Features

* add cron gate backstops and per-testid OTLP service name ([93fdfa1](https://github.com/opencadc/perfpulse/commit/93fdfa190c0322d0e252c68face38844bb1747a8))

## [0.1.15](https://github.com/opencadc/perfpulse/compare/v0.1.14...v0.1.15) (2026-06-16)


### Features

* bulk Skaha stress lifecycle and jobs-per-VU cap ([86455f9](https://github.com/opencadc/perfpulse/commit/86455f9e5df2d3609770d7cd79c1fa56a41b7398))

## [0.1.14](https://github.com/opencadc/perfpulse/compare/v0.1.13...v0.1.14) (2026-06-16)


### Features

* Phase 2 simplification — unified lifecycle, Grafana split, fixed footprint ([#19](https://github.com/opencadc/perfpulse/issues/19)) ([23dc113](https://github.com/opencadc/perfpulse/commit/23dc113d7fa6b6710812cf7839cb27ad57be9e6c))


### Bug Fixes

* workload OOM, cron Grafana queries, and campaign scaling ([0fda475](https://github.com/opencadc/perfpulse/commit/0fda4753fb610c5a0f681858cff6447eba6b9141))

## [0.1.13](https://github.com/opencadc/perfpulse/compare/v0.1.12...v0.1.13) (2026-06-15)


### Bug Fixes

* **perfpulse:** lifecycle evidence and OTLP reliability (#CADC-15790) ([cf7a98b](https://github.com/opencadc/perfpulse/commit/cf7a98b3622325f2b696ba63efe4f9359f87243a))
* **perfpulse:** lifecycle evidence and OTLP reliability (#CADC-15790) ([e48e504](https://github.com/opencadc/perfpulse/commit/e48e5044ae408a7d147f58a4ae7246dda63d1eb5))
* **test:** include sleep in cleanup k6 mock for Bun 1.2.12 ([7752451](https://github.com/opencadc/perfpulse/commit/7752451af8647fa6f125540107f85223799cf37d))
* **test:** raise helm cron template test timeout for CI ([6e26916](https://github.com/opencadc/perfpulse/commit/6e269161a88a08394455dc9f68284917e7eb2f6d))
* **test:** satisfy LifecycleMetrics typecheck in metric spies ([580537f](https://github.com/opencadc/perfpulse/commit/580537fc61512a2a264cca7613ab63a5a7e750d7))
* **test:** stop k6/metrics mock leaking into runtime tests ([f6e7717](https://github.com/opencadc/perfpulse/commit/f6e7717933ae0e93a59b78cf8716ed4604a8fa5b))

## [0.1.12](https://github.com/opencadc/perfpulse/compare/v0.1.11...v0.1.12) (2026-05-11)


### Bug Fixes

* **perfpulse:** dashboards and metrics ([d9277ca](https://github.com/opencadc/perfpulse/commit/d9277ca98342d27a21038d78af085784cfe15dc6))

## [0.1.11](https://github.com/opencadc/perfpulse/compare/v0.1.10...v0.1.11) (2026-05-11)


### Features

* **perfpulse:** working metrics dashboard ([ee18b33](https://github.com/opencadc/perfpulse/commit/ee18b33fd2f78a7c73baf26ff9037d19d254f14d))

## [0.1.10](https://github.com/opencadc/perfpulse/compare/v0.1.9...v0.1.10) (2026-05-11)


### Bug Fixes

* **dockefile:** deps ([195bb47](https://github.com/opencadc/perfpulse/commit/195bb4791c70c39813ae48f87efe6bbaff634853))

## [0.1.9](https://github.com/opencadc/perfpulse/compare/v0.1.8...v0.1.9) (2026-05-11)


### Features

* **helm:** deployment for campaigns and cronjob ([5c0df37](https://github.com/opencadc/perfpulse/commit/5c0df3748a408d1a3684582f2c599fe25694a00a))


### Bug Fixes

* **testrun:** imporvement to metrics generated ([cab03c2](https://github.com/opencadc/perfpulse/commit/cab03c2566e46451d1a0ebead8f48aa6e4adb407))

## [0.1.8](https://github.com/opencadc/perfpulse/compare/v0.1.7...v0.1.8) (2026-05-07)


### Features

* add Helm CI/CD for PerfPulse ([1fbfe2a](https://github.com/opencadc/perfpulse/commit/1fbfe2a5ecab777d9a8aea512462c40dccc984b6))

## [0.1.7](https://github.com/opencadc/perfpulse/compare/v0.1.6...v0.1.7) (2026-05-06)


### Features

* **perfpulse:** add spot benchmark and stress TestRuns ([a9f14fb](https://github.com/opencadc/perfpulse/commit/a9f14fb822619fd5d414855fd8745e391beac02d))
* **perfpulse:** working skaha, k8s, kueue spot / benchmarks ([b242636](https://github.com/opencadc/perfpulse/commit/b242636b8619c8c5c30d1a13199f934e4dcfb7f4))

## [0.1.6](https://github.com/opencadc/perfpulse/compare/v0.1.5...v0.1.6) (2026-05-05)


### Features

* add kueue spot validation slice ([dcbaab3](https://github.com/opencadc/perfpulse/commit/dcbaab3a80ef11fb23996e0a4da7ce05d91100d5))

## [0.1.5](https://github.com/opencadc/perfpulse/compare/v0.1.4...v0.1.5) (2026-05-05)


### Features

* support artifact links in run evidence ([8356a9c](https://github.com/opencadc/perfpulse/commit/8356a9cfe333ce78172aea86cc6b55e7dabc1c3f))

## [0.1.4](https://github.com/opencadc/perfpulse/compare/v0.1.3...v0.1.4) (2026-05-05)


### Bug Fixes

* bind Grafana dashboard to prod metrics ([2c85ab9](https://github.com/opencadc/perfpulse/commit/2c85ab9244259f49197660e3a28dd0fbe15f19fe))

## [0.1.3](https://github.com/opencadc/perfpulse/compare/v0.1.2...v0.1.3) (2026-05-05)


### Bug Fixes

* keep Grafana run panels queryable ([8c497bb](https://github.com/opencadc/perfpulse/commit/8c497bbc78c7c406d66adf6b34723a68ae8039bb))

## [0.1.2](https://github.com/opencadc/perfpulse/compare/v0.1.1...v0.1.2) (2026-05-05)


### Bug Fixes

* satisfy prod restricted security policy ([48d0fa8](https://github.com/opencadc/perfpulse/commit/48d0fa82d4f1d8701e46a83497f0e720c306290e))

## [0.1.1](https://github.com/opencadc/perfpulse/compare/v0.1.0...v0.1.1) (2026-05-04)


### Features

* add otlp deployment contract ([09dbe65](https://github.com/opencadc/perfpulse/commit/09dbe65fda33b0e6f576ec640a5b0053362e9017))
* add perfpulse runtime surfaces ([d2d62b1](https://github.com/opencadc/perfpulse/commit/d2d62b1567717c51594db0fefaf43f9623e3c7f5))
* **perpulse:** added initial implementation of perfpulse ([848711b](https://github.com/opencadc/perfpulse/commit/848711bebceb69086fea0dea93d78279e072d75d))
* **smoke:** added a small kind cluster based local implementation to check is the system works as expected ([b6b8f25](https://github.com/opencadc/perfpulse/commit/b6b8f254fea90e8292cf94f5ae16f364003f7f00))
