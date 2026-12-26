import "@testing-library/jest-dom/vitest";

import { forgetSharedReads } from "../src/api/client";

afterEach(forgetSharedReads);
