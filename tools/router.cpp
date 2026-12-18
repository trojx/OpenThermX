// Two signal layers, static keepouts, separate logic and bus regions.
// Search on a 50 um octilinear grid. The resulting tracks are checked by KiCad.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <queue>
#include <string>
#include <tuple>
#include <vector>
using namespace std;
constexpr int X = 1001, Y = 701, L = X * Y;
constexpr double step = .05;
struct Feature {
  string n;
  int z;
  double x, y, u, v, r;
  char type;
};
struct Pin {
  double x, y;
  int z;
};
vector<Feature> obs;
float distanceTo[L * 2], viaClear[L];
bool existing[L];
int cost[L * 2], previousNode[L * 2], dir[L * 2];
int idx(int x, int y, int z = 0) { return x + y * X + z * L; }
int gx(int i) { return i % X; }
int gy(int i) { return i % L / X; }
double distance2d(double x, double y) { return sqrt(x * x + y * y); }
int grid(double x) { return lround(x / step); }
double px(int i) { return gx(i) * step; }
double py(int i) { return gy(i) * step; }
void prepare(const string &n) {
  bool bus = n == "OT1" || n == "OT2" || n == "OT_C" || n == "OT_N" ||
             n == "OT_E1" || n == "OT_B" || n == "OT_P" || n == "OT_RX_A";
  static float base[2][L];
  if (!base[bus][0]) {
    for (int j = 0; j < Y; j++)
      for (int i = 0; i < X; i++) {
        double x = i * step, y = j * step;
        double edge = min({x-.29,49.71-x,y-.29,34.71-y});
        double region = bus ? max(x-36.1, min(x-25.8, 6.1-y))
                            : min(34.75-x, max(24.9-x,y-7.2));
        double space = min(edge,region);
        base[bus][idx(i, j)] = space;
      }
  }
  fill(existing, existing + L, false);
  for (int j = 0; j < Y; j++)
    for (int i = 0; i < X; i++) {
      double x = i * step, y = j * step;
      double space = base[bus][idx(i, j)];
      int k = idx(i, j);
      distanceTo[k] = distanceTo[k + L] = space;
      if (n != "GND" && !bus && x >= 7.8 && x <= 12.5 && y > 22.2 && y < 25.8) distanceTo[k+L] = -1;
      viaClear[k] = space;
      if (x >= 4 && x <= 12.5 && y > 22.5 && y < 25.5)
        viaClear[k] = -1;
    }
  for (const auto &o : obs) {
    bool same = o.n == n;
    if (same && o.type == 'v')
      existing[idx(grid(o.x), grid(o.y))] = true;
    if (same && o.type == 't')
      continue;
    double inc = o.r + .65;
    for (int j = max(0, grid(min(o.y, o.v) - inc));
         j <= min(Y - 1, grid(max(o.y, o.v) + inc)); j++)
      for (int i = max(0, grid(min(o.x, o.u) - inc));
           i <= min(X - 1, grid(max(o.x, o.u) + inc)); i++) {
        int k = idx(i, j);
        double x = i * step, y = j * step;
        double d;
        if (o.type == 'p')
          d = distance2d(max({0., o.x - x, x - o.u}),
                         max({0., o.y - y, y - o.v}));
        else if (o.type == 't') {
          double dx = o.u - o.x, dy = o.v - o.y;
          double t = clamp(
              ((x - o.x) * dx + (y - o.y) * dy) / (dx * dx + dy * dy), 0., 1.);
          d = distance2d(x - o.x - t * dx, y - o.y - t * dy) - o.r;
        } else
          d = distance2d(x - o.x, y - o.y) - o.r;
        double gap = o.n == "USB_D+" || o.n == "USB_D-"
                         ? (o.type == 't' ? .20 : .115)
                         : .12;
        if (!same)
          for (int z = 0; z < 2; z++)
            if (o.z < 0 || o.z == z)
              distanceTo[k + z * L] =
                  min(distanceTo[k + z * L], float(d - gap));
        viaClear[k] = min(viaClear[k], float(d - (same ? .07 : gap)));
      }
  }
}
void segment(string n, int z, double w, int a, int b) {
  if (a % L == b % L)
    return;
  obs.push_back({n, z, px(a), py(a), px(b), py(b), w / 2, 't'});
  cout << "t " << n << " " << z << " " << w << " " << px(a) << " " << py(a)
       << " " << px(b) << " " << py(b) << "\n";
}
void via(string n, int i) {
  if (existing[i % L])
    return;
  obs.push_back({n, -1, px(i), py(i), px(i), py(i), .25, 'v'});
  cout << "v " << n << " " << px(i) << " " << py(i) << "\n";
}
bool route(const string &n, double w, Pin a, Pin b) {
  int start = idx(grid(a.x), grid(a.y)), end = idx(grid(b.x), grid(b.y));
  bool plane = b.z == 2;
  fill(cost, cost + 2 * L, 100000000);
  using Node = tuple<int, int, int>;
  priority_queue<Node, vector<Node>, greater<Node>> q;
  auto visit = [&](int i, int c, int parent, int direction) {
    if (cost[i] <= c || distanceTo[i] < w / 2 - 1e-6)
      return;
    int dx = abs(gx(i) - gx(end)), dy = abs(gy(i) - gy(end));
    int h = plane ? 0 : 10 * max(dx, dy) + 4 * min(dx, dy);
    cost[i] = c;
    previousNode[i] = parent;
    dir[i] = direction;
    q.emplace(c + h, c, i);
  };
  for (int z : {0, 1})
    if (a.z < 0 || a.z == z)
      visit(start + L * z, 0, -1, -1);
  int dest = -1;
  const int moves[] = {1, 1 + X, X, X - 1, -1, -1 - X, -X, 1 - X};
  while (!q.empty()) {
    auto [f, c, i] = q.top();
    q.pop();
    if (c != cost[i])
      continue;
    int j = i % L, z = i / L;
    if (plane ? (viaClear[j] >= .25 || existing[j])
              : (j == end && (b.z < 0 || z == b.z))) {
      dest = i;
      break;
    }
    for (int d = 0; d < 8; d++) {
      int diff = abs(dir[i] - d);
      diff = min(diff, 8 - diff);
      int bend = dir[i] < 0 || !diff ? 0 : diff == 1 ? 24 : 90;
      int k = i + moves[d];
      if (k < z * L || k >= (z + 1) * L || abs(gx(k)-gx(i)) > 1) continue;
      int penalty = (distanceTo[k] < w / 2 + .05   ? 4
                     : distanceTo[k] < w / 2 + .12 ? 1
                                                   : 0);
      visit(k, c + ((d % 2) ? 14 : 10) + bend + penalty, i, d);
    }
    if (!plane && (viaClear[j] >= .25 || existing[j]))
      visit(j + (1 - z) * L, c + (existing[j] ? 70 : 1150), i, -1);
  }
  if (dest < 0)
    return false;
  if (plane)
    via(n, dest);
  int last = dest;
  for (int i = dest; i != -1; i = previousNode[i]) {
    int next = previousNode[i];
    if (next == -1 || dir[i] != dir[last] || i / L != last / L) {
      segment(n, i / L, w, last, i);
      last = i;
    }
    if (next != -1 && next / L != i / L) {
      via(n, i);
      last = next;
    }
  }
  return true;
}
int main() {
  char command;
  while (cin >> command) {
    string n;
    int z;
    double w, x, y, u, v, h;
    if (command == 'p') {
      cin >> n >> z >> x >> y >> w >> h;
      obs.push_back({n, z, x - w / 2, y - h / 2, x + w / 2, y + h / 2, 0, 'p'});
    } else if (command == 'h') {
      cin >> x >> y;
      obs.push_back({"HOLE", -1, x, y, x, y, 3.05, 'h'});
    } else if (command == 't') {
      cin >> n >> z >> w >> x >> y >> u >> v;
      obs.push_back({n, z, x, y, u, v, w / 2, 't'});
    } else if (command == 'v') {
      cin >> n >> x >> y >> w >> h;
      obs.push_back({n, -1, x, y, x, y, w / 2, 'v'});
    } else if (command == 'c') {
      Pin a, b;
      cin >> n >> w >> a.x >> a.y >> a.z >> b.x >> b.y >> b.z;
      prepare(n);
      if (!route(n, w, a, b)) {
        double reduced = max(.15, w * .65);
        bool ok = route(n, reduced, a, b);
        cerr << (ok ? "Neck" : "Failed") << " " << n << " " << a.x << "," << a.y
             << " -> " << b.x << "," << b.y << " " << reduced << "\n";
      }
    }
  }
}
