#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

struct DispatchInput {
    double load_mw;
    double solar_mw;
    double wind_mw;
    double thermal_capacity_mw;
    double thermal_cost_per_mwh;
    double thermal_emissions_t_per_mwh;
    double grid_capacity_mw;
    double grid_cost_per_mwh;
    double grid_emissions_t_per_mwh;
};

struct DispatchResult {
    double renewable_to_load_mw{};
    double thermal_dispatch_mw{};
    double grid_import_mw{};
    double curtailed_mw{};
    double unserved_mw{};
    double operating_cost{};
    double emissions_t{};
    double balance_error_mw{};
};

bool valid_non_negative(double value) {
    return std::isfinite(value) && value >= 0.0;
}

DispatchResult dispatch_one_hour(const DispatchInput& input) {
    const double values[] = {
        input.load_mw,
        input.solar_mw,
        input.wind_mw,
        input.thermal_capacity_mw,
        input.thermal_cost_per_mwh,
        input.thermal_emissions_t_per_mwh,
        input.grid_capacity_mw,
        input.grid_cost_per_mwh,
        input.grid_emissions_t_per_mwh,
    };
    for (double value : values) {
        if (!valid_non_negative(value)) {
            throw std::invalid_argument("all model inputs must be finite and non-negative");
        }
    }

    DispatchResult result;
    const double renewable = input.solar_mw + input.wind_mw;
    result.renewable_to_load_mw = std::min(input.load_mw, renewable);
    double remaining = input.load_mw - result.renewable_to_load_mw;
    result.curtailed_mw = renewable - result.renewable_to_load_mw;

    result.thermal_dispatch_mw = std::min(remaining, input.thermal_capacity_mw);
    remaining -= result.thermal_dispatch_mw;
    result.grid_import_mw = std::min(remaining, input.grid_capacity_mw);
    remaining -= result.grid_import_mw;
    result.unserved_mw = remaining;

    result.operating_cost =
        result.thermal_dispatch_mw * input.thermal_cost_per_mwh +
        result.grid_import_mw * input.grid_cost_per_mwh;
    result.emissions_t =
        result.thermal_dispatch_mw * input.thermal_emissions_t_per_mwh +
        result.grid_import_mw * input.grid_emissions_t_per_mwh;
    result.balance_error_mw =
        renewable + result.thermal_dispatch_mw + result.grid_import_mw -
        (input.load_mw + result.curtailed_mw - result.unserved_mw);
    return result;
}

bool nearly_equal(double left, double right) {
    return std::abs(left - right) < 1e-9;
}

int run_self_tests() {
    const DispatchInput balanced{
        100.0, 20.0, 10.0, 50.0, 50.0, 0.4, 40.0, 100.0, 0.5
    };
    const DispatchResult result = dispatch_one_hour(balanced);
    if (!nearly_equal(result.renewable_to_load_mw, 30.0) ||
        !nearly_equal(result.thermal_dispatch_mw, 50.0) ||
        !nearly_equal(result.grid_import_mw, 20.0) ||
        !nearly_equal(result.unserved_mw, 0.0) ||
        !nearly_equal(result.operating_cost, 4500.0) ||
        !nearly_equal(result.emissions_t, 30.0) ||
        !nearly_equal(result.balance_error_mw, 0.0)) {
        std::cerr << "self-test failed: balanced dispatch\n";
        return 1;
    }

    const DispatchResult shortage = dispatch_one_hour(
        DispatchInput{120.0, 10.0, 0.0, 10.0, 20.0, 0.3, 10.0, 80.0, 0.4}
    );
    if (!nearly_equal(shortage.unserved_mw, 90.0) ||
        !nearly_equal(shortage.balance_error_mw, 0.0)) {
        std::cerr << "self-test failed: shortage accounting\n";
        return 1;
    }

    try {
        (void)dispatch_one_hour(
            DispatchInput{-1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0}
        );
        std::cerr << "self-test failed: negative input was accepted\n";
        return 1;
    } catch (const std::invalid_argument&) {
        // Expected validation path.
    }

    std::cout << "C++ reference model self-tests passed.\n";
    return 0;
}

void print_result(const DispatchInput& input, const DispatchResult& result) {
    std::cout << std::fixed << std::setprecision(2);
    std::cout << "NESE C++ single-period reference dispatch\n";
    std::cout << "Load                 : " << input.load_mw << " MW\n";
    std::cout << "Solar + wind to load : " << result.renewable_to_load_mw << " MW\n";
    std::cout << "Thermal dispatch     : " << result.thermal_dispatch_mw << " MW\n";
    std::cout << "Grid imports         : " << result.grid_import_mw << " MW\n";
    std::cout << "Unserved load        : " << result.unserved_mw << " MW\n";
    std::cout << "Renewable curtailment: " << result.curtailed_mw << " MW\n";
    std::cout << "Operating cost       : " << result.operating_cost << "\n";
    std::cout << "Operational emissions: " << result.emissions_t << " t\n";
    std::cout << "Balance residual     : " << result.balance_error_mw << " MW\n";
}

int main(int argc, char* argv[]) {
    if (argc == 2 && std::string(argv[1]) == "--self-test") {
        return run_self_tests();
    }
    if (argc == 2 && std::string(argv[1]) == "--help") {
        std::cout << "Usage: nese-cpp [--help|--self-test]\n"
                  << "Without options, runs a deterministic one-hour reference case.\n";
        return 0;
    }
    if (argc != 1) {
        std::cerr << "Unknown arguments. Run 'nese-cpp --help'.\n";
        return 2;
    }

    try {
        const DispatchInput example{
            100.0, 24.0, 16.0, 45.0, 55.0, 0.42, 30.0, 110.0, 0.43
        };
        print_result(example, dispatch_one_hour(example));
    } catch (const std::exception& error) {
        std::cerr << "dispatch error: " << error.what() << '\n';
        return 2;
    }
    return 0;
}
