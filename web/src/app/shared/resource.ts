import { Resource } from '@angular/core';

/** A resource's value, or undefined while it has none. Reading `value()` after a failure throws. */
export function valueOf<T>(resource: Resource<T>): T | undefined {
  return resource.hasValue() ? resource.value() : undefined;
}
