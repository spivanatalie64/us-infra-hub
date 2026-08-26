# Maintainer: Natalie

pkgname=us-infra-hub
pkgver=0.1.0
pkgrel=1
pkgdesc='Unified gateway over US government and global internet infrastructure APIs'
url='https://gitlab.acreetionos.org/natalie/us-infra-hub'
arch=('any')
license=('Apache-2.0')
depends=('python')
makedepends=(
  'python-build'
  'python-installer'
  'python-hatchling'
)
source=("${pkgname}-${pkgver}.tar.gz::${url}/-/archive/v${pkgver}/${pkgname}-v${pkgver}.tar.gz")
sha512sums=('SKIP')

build() {
  cd ${pkgname}-v${pkgver}
  python -m build --wheel --no-isolation
}

package() {
  cd ${pkgname}-v${pkgver}
  python -m installer --destdir="${pkgdir}" dist/*.whl
  install -Dm 644 LICENSES/Apache-2.0.txt -t "${pkgdir}/usr/share/licenses/${pkgname}"
  install -Dm 644 README.md -t "${pkgdir}/usr/share/doc/${pkgname}"
  install -Dm 644 us-infra-hub.1 -t "${pkgdir}/usr/share/man/man1"
}

# vim: ts=2 sw=2 et:
