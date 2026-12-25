// What runs before each Angular spec: nothing that another one left is still there. A test that fails can skip its own
// cleaning, and without this the tests after it would fail too and hide the one that is wrong.
import { TestBed } from '@angular/core/testing';

beforeEach(() => {
  TestBed.resetTestingModule();
  localStorage.clear();
  sessionStorage.clear();
});
