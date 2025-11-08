#pragma once
namespace Eloquent {
    namespace ML {
        namespace Port {
            class DecisionTree {
                public:
                    int predict(float *x) {
                        // x[0] = temp, x[1] = hum
                        if (x[0] < 28.0) {
                            return 3;  // Relay3 ON, others OFF
                        }
                        else if (x[0] <= 34.0) {
                            if (x[1] <= 69.5) {
                                return 0;  // relay1=0, relay2=0
                            }
                            else {
                                return 1;  // relay1=0, relay2=1
                            }
                        }
                        else {
                            if (x[1] <= 69.5) {
                                return 2;  // relay1=1, relay2=0
                            }
                            else {
                                return 0;  // relay1=1, relay2=1
                            }
                        }
                    }
                protected:
            };
        }
    }
}
