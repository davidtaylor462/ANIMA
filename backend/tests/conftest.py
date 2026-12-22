import pytest

from tests.fakes import Driver


@pytest.fixture
async def drive(tmp_path):
    drivers = []

    def build(**kwargs):
        drivers.append(Driver(tmp_path, **kwargs))
        return drivers[-1]

    yield build
    for driver in drivers:
        await driver.close()
