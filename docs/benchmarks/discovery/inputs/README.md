# Prospective application inputs

The job shop benchmark collection comes from the public MIT-licensed [job-shop-lib release 1.7.2](https://pypi.org/project/job-shop-lib/1.7.2/). Its original [license](LICENSE.md) accompanies the data. Each entry credits the original instance authors in metadata. Reproduction needs only the data, without importing the package or its dependencies. The wheel SHA-256 is `7bbd8df63bbab2907181c34b258ea474c0be887cece578c1cedf253366c4cc53`. The decompressed `jobshop.json.gz` contains the exact `job_shop_lib/benchmarking/benchmark_instances.json` bytes, SHA-256 `17d12fcb317057188a00deab413b2b321b0ab2d9b2526ae8c9676e33b6b4d0a4`.

`names.json` contains the sorted distinct distribution names in the libRSI lockfile whose SHA-256 is `35d28342b28011e86435a45e112d14c53b95fe88c323cfd1bf9dda223553bc47`. These are dependency metadata. The software study measures the release of [packaging](https://pypi.org/project/packaging/26.4/) distributed under the Apache or BSD license.

Other inputs resolve from the documented public distributions, with exact package versions and content hashes in the protocol. The source adapters exclude duplicate entities before creating any split. The repository does not redistribute the package source texts, raw medical measurements or digit images.

* SciPy [special function documentation](https://docs.scipy.org/doc/scipy/reference/special.html), authored cross-references, BSD-3-Clause.
* Scikit-learn Python test modules and NumPy numerical validation vectors, BSD-3-Clause.
* [UCI Wine](https://doi.org/10.24432/C5PC7J) by Aeberhard and Forina, [Wisconsin Diagnostic](https://doi.org/10.24432/C5DW2B) by Wolberg, Street and Mangasarian, and [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49) by Alpaydin and Kaynak. The studies use the releases supplied by scikit-learn. UCI distributes these datasets under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Analysis partitions data by distinct measurements, standardizes predictive features within training, and varies image intensity in the research stream.
