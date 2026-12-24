module fir4_filter (
    input clk,
    input rst,
    input valid_in,
    input signed [15:0] x_in,
    input signed [15:0] c0,
    input signed [15:0] c1,
    input signed [15:0] c2,
    input signed [15:0] c3,
    output reg valid_out,
    output reg signed [15:0] y_out
);

    reg signed [15:0] d0, d1, d2;

    wire signed [31:0] p0, p1, p2, p3;
    wire signed [35:0] mac;
    wire signed [35:0] scaled;

    assign p0 = x_in * c0;
    assign p1 = d0 * c1;
    assign p2 = d1 * c2;
    assign p3 = d2 * c3;

    assign mac = $signed({{4{p0[31]}}, p0})
               + $signed({{4{p1[31]}}, p1})
               + $signed({{4{p2[31]}}, p2})
               + $signed({{4{p3[31]}}, p3});

    assign scaled = mac >>> 8;

    always @(posedge clk) begin
        if (rst) begin
            d0        <= 16'sd0;
            d1        <= 16'sd0;
            d2        <= 16'sd0;
            valid_out <= 1'b0;
            y_out     <= 16'sd0;
        end else begin
            valid_out <= valid_in;

            if (valid_in) begin
                if (scaled > 36'sd32767)
                    y_out <= 16'sh7FFF;
                else if (scaled < -36'sd32768)
                    y_out <= 16'sh8000;
                else
                    y_out <= scaled[15:0];

                d0 <= x_in;
                d1 <= d0;
                d2 <= d1;
            end
        end
    end

endmodule
