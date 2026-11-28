import { ActivatedRoute } from '@angular/router';

/** A route parameter, looked up on the route and then its parents ('' if missing). */
export function routeParam(route: ActivatedRoute, name: string): string {
  let snapshot: ActivatedRoute['snapshot'] | null = route.snapshot;
  while (snapshot) {
    const value = snapshot.paramMap.get(name);
    if (value) {
      return value;
    }
    snapshot = snapshot.parent;
  }
  return '';
}
